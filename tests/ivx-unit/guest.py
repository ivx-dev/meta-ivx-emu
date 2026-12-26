"""A unit from its first start to a bundle, with the real Mender server; the key that it made is announced, and no other hand is on it.

    python3 guest.py IVX IMAGE.wic RUN PORT NAME [--packages FOLDER | --given FOLDER]

IMAGE has the package ivx-unit. The unit NAME gets its pack and its image by the commands of ivxemu.unit (their places: IVXEMU_UNITS,
IVXEMU_PKI, IVXEMU_MENDER_ENV, IVXEMU_MENDER_CERT); this test lays nothing into the guest and only looks. RUN: a new folder.
--packages: the .rpm files of the image's own bundle: the same ones as a new release go in through the server.
--given: the finished, signed bundle of make_given.py in their place. An empty image (IVX_BARE) needs it: it cannot say which Qt they are for.
It leaves on the server: the device, and with --packages an artifact and its deployment.
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import two  # noqa: E402
import zone  # noqa: E402

sys.path.insert(0, str(HERE.parent / "ivx-update-modules"))
import guest as G  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("ivx", type=pathlib.Path)
p.add_argument("image", type=pathlib.Path)
p.add_argument("run", type=pathlib.Path)
p.add_argument("port", type=int)
p.add_argument("name")
p.add_argument("--packages", type=pathlib.Path)
p.add_argument("--given", type=pathlib.Path)
a = p.parse_args()
assert a.port != 2272, "that is the owner's guest"
a.ivx, a.image, a.run = (x.resolve() for x in (a.ivx, a.image, a.run))
assert not a.run.exists(), "RUN is there already"
sys.path.insert(0, str(a.ivx / "integration/emu"))
from ivxemu import fleet, unit  # noqa: E402

KERNEL = next(k for k in (a.image.parent / "bzImage-qemux86-64.bin", a.image.with_name("kernel")) if k.exists())
bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("PASS" if ok else "FAIL", what, more, flush=True)
    return ok


def until(what, look, seconds, begin):
    end, last = time.monotonic() + seconds, ""
    while time.monotonic() < end:
        try:
            last = look()
            if last:
                return check(what, True, f"- {time.monotonic() - begin:.0f} s after the start")
        except (RuntimeError, AssertionError, KeyError, subprocess.TimeoutExpired) as e:
            last = str(e)[-300:]
        time.sleep(1)
    return check(what, False, f"- not within {seconds} s: {last}")


def guest(image, run):
    """The guest as the image has it: no unit masked."""
    g = G.Guest(a.ivx, KERNEL.parent / image.name, run, a.port)
    g.vm.cfg.image, g.vm.cfg.kernel = str(image), str(KERNEL)
    g.vm.cfg.append = " ".join(w for w in g.vm.cfg.append.split(" ") if not w.startswith("systemd.mask=mender"))
    return g


def enrolled(g, begin, first, asked=False):
    """asked: it had to ask before the server could be told, so its first call was refused."""
    until("the server has accepted the unit", lambda: server.status(dev["id"]) == "accepted", 300 if asked else 120, begin)     # it asks once Theia has said "parked", looked at each minute
    until("Theia runs, and says parked if there is an application", lambda: g.ssh(two.Unit.STATE, timeout=10)[0] == 0, 90, begin)
    until("the client has its authorization", lambda: g.ssh("journalctl -b -u mender-authd -o cat | grep -q 'received new authorization'", timeout=10)[0] == 0, 150, begin)
    if not asked:
        check("nobody was refused", g.ssh("journalctl -b -u mender-authd -o cat | grep -c Unauthorized")[1].strip() == "0")
    said = g.ssh("/usr/share/mender/identity/mender-device-identity")[1].strip()
    check("the unit names itself by its pack", said == f"device_id={ident}", said)
    check("the pack is gone from the boot partition", g.ssh("mountpoint -q /boot && ! ls /boot | grep -i ivx-unit")[0] == 0, g.ssh("ls /boot")[1].replace("\n", " "))
    log = g.ssh("journalctl -b -u ivx-unit -o cat --no-pager")[1]
    check("ivx-unit " + ("took it" if first else "had nothing to do"), (f"this unit is {ident}" in log) == first and "PRIVATE" not in log, log.strip()[-200:])
    modes = g.ssh("stat -c '%a %U %G %n' /etc/theia/pki/* /security-zone/certs/update.pub /var/lib/mender/device-id")[1].splitlines()
    check("the keys are where they belong", modes == ["644 root theia /etc/theia/pki/ca.crt", "644 root theia /etc/theia/pki/device.crt", "640 root theia /etc/theia/pki/device.key",
                                                      "644 root root /security-zone/certs/update.pub", "644 root root /var/lib/mender/device-id"], modes)
    lies = g.must(zone.IN_A_FILE)
    check("no private key for the server in a file", not lies, lies)
    failed = g.ssh("systemctl --failed --no-legend; systemctl show -p NRestarts --value theia-supervisor ivx-system-ui nina-car-core | sort -u")[1].split()
    check("no unit failed or started twice", failed == ["0"], failed)
    if g.must("sed -n 's/^current //p' /var/lib/ivx/bundles/state") == "nothing":
        return
    until("the plugins run under the supervisor", lambda: int(g.ssh("PATH=$PATH:/opt/theia/bin; theia-tree list | grep -c ivx-", timeout=20)[1].split()[-1]) >= 5, 60, begin)


server = fleet.Mender()
ident = unit.make(a.name, "10.0.2.2", local_ca=True)
assert not server.find(device_id=ident), "the server knows that name already"
a.run.mkdir(parents=True)
card = unit.into(a.image, a.name, a.run / f"{a.name}.wic")
g = guest(card, a.run / "one")
try:
    print("-- the first start", flush=True)
    begin = time.monotonic()
    g.on(fresh=True)
    key, told = zone.announce(g, server, unit, a.name)
    print("the server says of", a.name, told, flush=True)
    dev = server.find(device_id=ident)[0]
    enrolled(g, begin, True)
    if a.given:
        name, f, made = zone.given(a.given, "unit")
    elif a.packages:
        b = G.Bundles(a.packages, a.run / "bundles")
        b.theia, b.qt = g.must("rpm -q --qf '%{VERSION}' theia-runtime"), g.must("rpm -q --qf '%{VERSION}' qtbase")
        name = f"unit-{time.strftime('%m%d%H%M')}"
        b.make(name, "r1")
        f, made = b.artifact(name, "ivx-emu"), b.made[name]
    if a.given or a.packages:
        print("-- a bundle from the server", flush=True)
        server.upload(f)
        server.deploy(name, [dev["id"]])
        t = time.monotonic()
        until("the unit names the bundle to the server", lambda: name in json.dumps(server.inventory(dev["id"])), 300, t)
        until("its packages are in", lambda: dict(x.split() for x in g.must("rpm -q --qf '%{NAME} %{VERSION}-%{RELEASE}\\n' " + " ".join(made)).splitlines()) == made, 20, t)
    print("-- the power goes, and a second start", flush=True)
    time.sleep(3)
    g.cut()
    begin = time.monotonic()
    g.on()
    enrolled(g, begin, False)
    check("its key is the same after it", zone.print_of(g.must(f"cat {zone.PUBLIC}")) == key)
    g.vm.stop()
    print("-- the card written anew, with the same pack", flush=True)
    (a.run / "one/disk.qcow2").unlink()
    begin = time.monotonic()
    g.on(fresh=True)
    new, told = zone.announce(g, server, unit, a.name, new_key=True)
    check("it has made another key", new != key)
    enrolled(g, begin, True, asked=True)
    check("it is one device at the server, with the new key alone", len(server.find(device_id=ident)) == 1 and zone.one_key(server, ident, new))
finally:
    g.vm.stop()
    zone.clear(a.run, bad or sys.exc_info()[0])
print("ALL GOOD" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
