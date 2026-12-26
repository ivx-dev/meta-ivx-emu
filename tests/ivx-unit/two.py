"""Two units of one and the same image, each with its own pack, started at the same time: nothing of the one is in the other.

    python3 two.py IVX IMAGE.wic RUN PORT NAME (--packages FOLDER | --given FOLDER) [--by ground-station] [--windows]

The units are NAME-a and NAME-b, at PORT and PORT + 1. Each makes its key for the server at its first start, in its security zone; its
public half is announced then. --by ground-station: it tells the server, and not this test by Mender's API (ivxemu.unit); a unit that
comes with a new key, on a new disc, is always told by Mender's API.
--windows: both screens are shown on this desk. Keys are compared by the fingerprint of their public half. For the rest see guest.py.
--given: the finished, signed bundle of make_given.py; an empty image (IVX_BARE) needs it.
The units, their artifact and deployments stay on the server: `ids` in RUN names them.
"""
import argparse
import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zone  # noqa: E402
from zone import print_of  # noqa: E402

sys.path.insert(0, str(HERE.parent / "ivx-update-modules"))
import guest as G  # noqa: E402

GONE = "ivx-plugin-videos"
bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("PASS" if ok else "FAIL", what, more, flush=True)
    return ok


def until(what, look, seconds):
    begin, last = time.monotonic(), ""
    while time.monotonic() - begin < seconds:
        try:
            last = look()
            if last:
                return check(what, True, f"- {time.monotonic() - begin:.0f} s")
        except (RuntimeError, AssertionError, KeyError, ValueError, subprocess.TimeoutExpired) as e:
            last = str(e)[-300:]
        time.sleep(1)
    return check(what, False, f"- not within {seconds} s: {last}")


class Unit:
    # Of an empty base nobody says that the car is parked: there Theia runs, and that is all.
    STATE = "case $(PATH=$PATH:/opt/theia/bin theia-state) in PARKED) ;; RUNNING) grep -q '^current nothing$' /var/lib/ivx/bundles/state ;; *) false ;; esac"

    def __init__(self, a, unit, fleet, name, port):
        self.unit, self.server, self.name, self.dir, self.by = unit, fleet.Mender(), name, a.run / name, a.by
        self.ident = unit.make(name, "10.0.2.2", local_ca=True)
        assert not self.server.find(device_id=self.ident), f"the server knows {name} already"
        self.dir.mkdir(parents=True)
        card = unit.into(a.image, name, self.dir / f"{name}.wic")
        self.g = G.Guest(a.ivx, a.image, self.dir / "run", port)
        cfg = self.g.vm.cfg
        cfg.image, cfg.kernel, cfg.name = str(card), str(a.image.with_name("bzImage-qemux86-64.bin")), f"{name}"
        cfg.append = " ".join(w for w in cfg.append.split(" ") if not w.startswith("systemd.mask=mender"))
        if a.windows:
            cfg.display = "gtk"
        pack = unit.UNITS / name                                     # its private half is on the card alone
        self.keys = {"theia": print_of(unit.known(name)[1]),
                     "certificate": hashlib.sha256((pack / "theia.crt").read_bytes()).hexdigest()[:16], "id": self.ident}

    def announce(self, new_key=False):
        """The key that the unit has made, to the server. The unit's own keys are complete with it."""
        self.keys["mender"], self.told = zone.announce(self.g, self.server, self.unit, self.name, self.by, new_key)
        self.dev = self.server.find(device_id=self.ident)[0]["id"]

    def has_keys(self):
        """What the running unit has, by the public halves."""
        out = self.g.must("""p() { tr -d ' \\n' | sha256sum | cut -c1-16; }
            p < /security-zone/certs/update.pub; openssl pkey -in /etc/theia/pki/device.key -pubout | p
            sha256sum < /etc/theia/pki/device.crt | cut -c1-16; /usr/share/mender/identity/mender-device-identity""").split()
        return {"mender": out[0], "theia": out[1], "certificate": out[2], "id": out[3].removeprefix("device_id=")}

    def ready(self):
        def look():
            return self.g.ssh("journalctl -b -u mender-authd -o cat | grep -q 'received new authorization' && " + self.STATE, timeout=20)[0] == 0
        until(f"{self.name}: authorized, Theia runs, parked if it has an application", look, 180)
        check(f"{self.name}: it has the keys and the name of its own pack, and the key it was announced with", self.has_keys() == self.keys, self.keys)
        check(f"{self.name}: one key at the server, accepted", zone.one_key(self.server, self.ident, self.keys["mender"]))
        lies = self.g.must(zone.IN_A_FILE)
        check(f"{self.name}: no private key for the server in a file", not lies, lies)
        said = self.g.ssh("ls /boot; journalctl -b -o cat | grep -c 'PRIVATE KEY'; systemctl --failed --no-legend")[1].split()
        check(f"{self.name}: no pack left, no key in the journal, no failed unit", said == ["EFI", "bzImage", "loader", "0"], said)

    def bundle(self):
        return self.g.must("sed -n 's/^current //p' /var/lib/ivx/bundles/state")

    def plugin(self):
        return self.g.ssh(f"rpm -q {GONE}")[0] == 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ivx", type=pathlib.Path)
    p.add_argument("image", type=pathlib.Path)
    p.add_argument("run", type=pathlib.Path)
    p.add_argument("port", type=int)
    p.add_argument("name")
    p.add_argument("--packages", type=pathlib.Path)
    p.add_argument("--given", type=pathlib.Path)
    p.add_argument("--by", choices=["mender", "ground-station"], default="mender")
    p.add_argument("--windows", action="store_true")
    a = p.parse_args()
    if bool(a.packages) == bool(a.given):
        p.error("--packages or --given")
    a.ivx, a.image, a.run, a.packages = (x and x.resolve() for x in (a.ivx, a.image, a.run, a.packages))
    assert 2272 not in (a.port, a.port + 1), "that is the owner's guest"
    assert not a.run.exists(), "RUN is there already"
    sys.path.insert(0, str(a.ivx / "integration/emu"))
    from ivxemu import fleet, unit
    server, pool = fleet.Mender(), concurrent.futures.ThreadPoolExecutor(2)
    A, B = (Unit(a, unit, fleet, f"{a.name}-{x}", a.port + i) for i, x in enumerate("ab"))
    ids = set()

    def both(f):
        return list(pool.map(f, (A, B)))
    names = [{"device_id": u.ident} for u in (A, B)] + [{"mac": u.g.vm.cfg.address} for u in (A, B)]

    def only_these():
        """Under every name that the two could have, the server knows these two and no other. (Others use the server too.)"""
        got = [d["id"] for d in server.devices() if d["identity_data"] in names]
        return sorted(got) == sorted(ids) or print("      the server has", got)
    try:
        check("the server knows neither", only_these())
        print("-- both start at the same time", flush=True)
        both(lambda u: u.g.on(fresh=True))
        both(Unit.announce)
        ids |= {A.dev, B.dev}
        (a.run / "ids").write_text(f"{A.name} {A.dev}\n{B.name} {B.dev}\n")
        check(f"announced by {a.by}: two units", len(ids) == 2 and only_these(), (A.told, B.told))
        check("no key of the one is the other's", not set(A.keys.values()) & set(B.keys.values()))
        both(Unit.ready)
        check("no third unit at the server", only_these())

        print("-- a bundle without one plugin, to the first alone", flush=True)
        had = B.bundle(), B.plugin()                                 # an empty image has neither
        if a.given:
            name, f, _ = zone.given(a.given, "two")
        else:
            b, name = G.Bundles(a.packages, a.run / "bundles"), f"two-{time.strftime('%m%d%H%M')}"
            b.theia, b.qt = A.g.must("rpm -q --qf '%{VERSION}' theia-runtime"), A.g.must("rpm -q --qf '%{VERSION}' qtbase")
            b.make(name, "r1", without=[GONE])
            f = b.artifact(name, "ivx-emu")
        server.upload(f)
        server.deploy(name, [A.dev])
        until("the first names it to the server", lambda: name in json.dumps(server.inventory(A.dev)), 300)
        check("the first has it, and the plugin is gone", (A.bundle(), A.plugin()) == (name, False))
        check("the second is as it was", (B.bundle(), B.plugin()) == had, had)
        server.deploy(name, [B.dev])
        until("then the second names it too", lambda: name in json.dumps(server.inventory(B.dev)), 300)
        check("the second has it, and the plugin is gone", (B.bundle(), B.plugin()) == (name, False))

        print("-- the power goes in both", flush=True)
        time.sleep(3)
        both(lambda u: u.g.cut())
        both(lambda u: u.g.on())
        both(Unit.ready)
        check("both have their bundle still", (A.bundle(), B.bundle()) == (name, name))

        print("-- the first on a new disc with its own pack", flush=True)
        A.g.vm.stop()
        pid = B.g.must("systemctl show -p MainPID ivx-system-ui theia-supervisor")
        former = dict(A.keys)
        A.g.on(fresh=True)
        A.announce(new_key=True)
        check("it has made another key, and the rest is as it was", A.keys["mender"] != former["mender"] and dict(A.keys, mender=0) == dict(former, mender=0))
        A.ready()
        check("it is the same unit", only_these())
        check("the second has not noticed", (B.g.must("systemctl show -p MainPID ivx-system-ui theia-supervisor"), B.bundle()) == (pid, name))

        print("-- the first's key under the second's name", flush=True)
        code, taken = zone.under_another_name(A.g, server, B.ident, B.dev)
        check("CONTROL: the signature was right, the server kept the request", taken)
        check("it is refused", code == 401, code)
        check("the second goes on with its own key", zone.one_key(server, B.ident, B.keys["mender"]))
    finally:
        both(lambda u: u.g.vm.stop())
        zone.clear(a.run, bad or sys.exc_info()[0])
    print("ALL GOOD" if not bad else f"{bad} FAILED")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
