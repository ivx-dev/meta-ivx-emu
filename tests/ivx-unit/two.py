"""Two units of one and the same image, each with its own pack, started at the same time: nothing of the one is in the other.

    python3 two.py IVX IMAGE.wic RUN PORT NAME --packages FOLDER [--by ground-station] [--windows]

The units are NAME-a and NAME-b, at PORT and PORT + 1. --by ground-station: it registers them and not Mender's API (ivxemu.unit).
--windows: both screens are shown on this desk. Keys are compared by the fingerprint of their public half. For the rest see guest.py.
The units, their artifact and deployments stay on the server: `ids` in RUN names them.
"""
import argparse
import base64
import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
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


def openssl(*args, data=None):
    return subprocess.run(["openssl", *args], input=data, check=True, capture_output=True).stdout


def print_of(public_pem):
    return hashlib.sha256("".join(public_pem.split()).encode()).hexdigest()[:16]


class Unit:
    # Of an empty base nobody says that the car is parked: there Theia runs, and that is all.
    STATE = "case $(PATH=$PATH:/opt/theia/bin theia-state) in PARKED) ;; RUNNING) grep -q '^current nothing$' /var/lib/ivx/bundles/state ;; *) false ;; esac"

    def __init__(self, a, unit, fleet, name, port):
        self.unit, self.server, self.name, self.dir = unit, fleet.Mender(), name, a.run / name
        self.ident = unit.make(name, "10.0.2.2")
        self.told = unit.register(self.server, name) if a.by == "mender" else unit.register_gs(name)
        self.dev = self.server.find(device_id=self.ident)[0]["id"]
        self.dir.mkdir(parents=True)
        card = unit.into(a.image, name, self.dir / f"{name}.wic")
        self.g = G.Guest(a.ivx, a.image, self.dir / "run", port)
        cfg = self.g.vm.cfg
        cfg.image, cfg.kernel, cfg.name = str(card), str(a.image.with_name("bzImage-qemux86-64.bin")), f"{name}"
        cfg.append = " ".join(w for w in cfg.append.split(" ") if not w.startswith("systemd.mask=mender"))
        if a.windows:
            cfg.display = "gtk"
        pack = unit.UNITS / name
        self.keys = {"mender": print_of(unit._public(pack / "mender.pem")), "theia": print_of(unit._public(pack / "theia.key")),
                     "certificate": hashlib.sha256((pack / "theia.crt").read_bytes()).hexdigest()[:16], "id": self.ident}

    def has_keys(self):
        """What the running unit has, by the public halves."""
        out = self.g.must("""p() { tr -d ' \\n' | sha256sum | cut -c1-16; }
            openssl pkey -in /var/lib/mender/mender-agent.pem -pubout | p; openssl pkey -in /etc/theia/pki/device.key -pubout | p
            sha256sum < /etc/theia/pki/device.crt | cut -c1-16; /usr/share/mender/identity/mender-device-identity""").split()
        return {"mender": out[0], "theia": out[1], "certificate": out[2], "id": out[3].removeprefix("device_id=")}

    def ready(self):
        def look():
            return self.g.ssh("journalctl -b -u mender-authd -o cat | grep -q 'received new authorization' && " + self.STATE, timeout=20)[0] == 0
        until(f"{self.name}: authorized, Theia runs, parked if it has an application", look, 180)
        check(f"{self.name}: it has the keys and the name of its own pack", self.has_keys() == self.keys, self.keys)
        sets = [x["status"] for x in self.server.find(device_id=self.ident)[0]["auth_sets"]]
        check(f"{self.name}: one key at the server, accepted", sets == ["accepted"], sets)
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
    p.add_argument("--packages", type=pathlib.Path, required=True)
    p.add_argument("--by", choices=["mender", "ground-station"], default="mender")
    p.add_argument("--windows", action="store_true")
    a = p.parse_args()
    a.ivx, a.image, a.run, a.packages = (x.resolve() for x in (a.ivx, a.image, a.run, a.packages))
    assert 2272 not in (a.port, a.port + 1), "that is the owner's guest"
    assert not a.run.exists(), "RUN is there already"
    sys.path.insert(0, str(a.ivx / "integration/emu"))
    from ivxemu import fleet, unit
    server, pool = fleet.Mender(), concurrent.futures.ThreadPoolExecutor(2)
    A, B = (Unit(a, unit, fleet, f"{a.name}-{x}", a.port + i) for i, x in enumerate("ab"))
    both, ids = lambda f: list(pool.map(f, (A, B))), {A.dev, B.dev}
    (a.run / "ids").write_text(f"{A.name} {A.dev}\n{B.name} {B.dev}\n")
    names = [{"device_id": u.ident} for u in (A, B)] + [{"mac": u.g.vm.cfg.address} for u in (A, B)]

    def only_these():
        """Under every name that the two could have, the server knows these two and no other. (Others use the server too.)"""
        got = [d["id"] for d in server.devices() if d["identity_data"] in names]
        return sorted(got) == sorted(ids) or print("      the server has", got)
    try:
        check(f"registered by {a.by}: two units", only_these(), (A.told, B.told))
        check("nothing of the two packs is the same", not set(A.keys.values()) & set(B.keys.values()))
        print("-- both start at the same time", flush=True)
        both(lambda u: u.g.on(fresh=True))
        both(Unit.ready)
        check("no third unit at the server", only_these())

        print("-- a bundle without one plugin, to the first alone", flush=True)
        b = G.Bundles(a.packages, a.run / "bundles")
        b.theia, b.qt = A.g.must("rpm -q --qf '%{VERSION}' theia-runtime"), A.g.must("rpm -q --qf '%{VERSION}' qtbase")
        name, had = f"two-{time.strftime('%m%d%H%M')}", B.bundle()
        b.make(name, "r1", without=[GONE])
        server.upload(b.artifact(name, "ivx-emu"))
        server.deploy(name, [A.dev])
        until("the first names it to the server", lambda: name in json.dumps(server.inventory(A.dev)), 300)
        check("the first has it, and the plugin is gone", (A.bundle(), A.plugin()) == (name, False))
        check("the second is as it was", (B.bundle(), B.plugin()) == (had, True), B.bundle())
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
        A.g.on(fresh=True)
        A.ready()
        check("it is the same unit", only_these())
        check("the second has not noticed", (B.g.must("systemctl show -p MainPID ivx-system-ui theia-supervisor"), B.bundle()) == (pid, name))

        print("-- the first's key under the second's name", flush=True)
        key = unit.UNITS / A.name / "mender.pem"
        body = a.run / "asked"
        body.write_text(json.dumps({"id_data": json.dumps({"device_id": B.ident}), "pubkey": unit._public(key), "tenant_token": ""}))
        sign = base64.b64encode(openssl("pkeyutl", "-sign", "-rawin", "-inkey", str(key), "-in", str(body))).decode()
        try:
            r = urllib.request.Request(server.url + "/api/devices/v1/authentication/auth_requests", data=body.read_bytes(), method="POST",
                                       headers={"Content-Type": "application/json", "X-MEN-Signature": sign})
            code = urllib.request.urlopen(r, context=server.ctx, timeout=30).status
        except urllib.error.HTTPError as e:
            code = e.code
        check("it is refused", code == 401, code)
        for s in server.find(device_id=B.ident)[0]["auth_sets"]:          # the server keeps what asked: this one was ours
            if s["status"] == "pending" and print_of(s["pubkey"]) == A.keys["mender"]:
                server._req("DELETE", f"/api/management/v2/devauth/devices/{B.dev}/auth/{s['id']}")
        check("the second goes on with its own key", [print_of(s["pubkey"]) for s in server.find(device_id=B.ident)[0]["auth_sets"]] == [B.keys["mender"]])
    finally:
        both(lambda u: u.g.vm.stop())
    print("ALL GOOD" if not bad else f"{bad} FAILED")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
