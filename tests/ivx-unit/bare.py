"""Two bare units (Theia and the shell, no Nina, no plugin) become whole cars over the air: started, enrolled, then the first bundle.

    python3 bare.py IVX BARE.wic RUN PORT NAME1 NAME2 --bundle FILE.mender --packages FOLDER [--by ground-station] [--windows] [--make-bare] [--updates] [--stand] [--enrol-only]

FILE.mender is the bundle whose packages lie in FOLDER with their list `bundle`. Mender's server says who gets it: NAME1 first, alone.
--windows: both screens on this desk, titled with the units' names; the two guests run on when this has ended (their processes are in
RUN/pids). --make-bare: BARE.wic is a whole image, and what a bundle brings is taken out of the guests first: a rehearsal, which does not
show whether a really bare image has the libraries. --updates: then NAME1 alone gets four more, one after the other: a plugin in a newer
build, two plugins gone, both there again, and one with a plugin that dies, which must be taken back; NAME2 must not notice. --stand: the units stand already, bare and unknown to the server, as open.py
left them: RUN/NAME has NAME.wic, run/ and pid. They are registered now, switched off and on again, and go the same way.
--enrol-only: ends when both are enrolled and each other's key was refused; nothing is installed, and --bundle and --packages are not asked for.
The keys, the server and the ground station's key: see ivxemu.unit and two.py.
"""
import argparse
import base64
import concurrent.futures
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import two  # noqa: E402
from two import check, until  # noqa: E402

BROUGHT = "^(nina-car-[a-z]+|ivx-nina-view|ivx-plugin-[a-z-]+)$"
HAS = "rpm -qa --qf '%{NAME}\\n' | grep -E '" + BROUGHT + "' | grep -v -x ivx-plugin-tool | sort"
VERSIONS = "rpm -qa --qf '%{NAME} %{VERSION}-%{RELEASE}\\n'"
# The packages go by rpm; the car's own bundle becomes one of the packages that stay; rights and kept folders are put aside.
MAKE_BARE = r"""set -e; cd /var/lib/ivx/bundles; now=$(sed -n 's/^current //p' state)
gone=$(HAS); [ -n "$gone" ]; mkdir bare /var/aside
sed 's/^name .*/name bare/' $now/bundle > /var/aside/list; for p in $gone; do sed -i "/^package $p /d" /var/aside/list; done
for f in $(sed -n 's/^package .* //p' /var/aside/list); do cp $now/$f bare/; done; cp /var/aside/list bare/bundle
printf 'current bare\nformer -\n' > state
systemctl stop nina-car-core ivx-system-ui theia-supervisor
rpm -e --nodeps $gone
for t in $(ls /etc/ivx/vehicle | grep -E '^ivx-(cabin|car-manual|climate|diagnostics|navigation)'); do mv /etc/ivx/vehicle/$t /var/aside/; done
mv /var/lib/ivx-plugin-state /var/aside/; userdel nina 2>/dev/null || true; sync"""


class Standing(two.Unit):
    """One that was started bare with its pack, Mender's client held back, by another process: PID, PORT and disk are its own still."""

    def __init__(self, a, unit, fleet, name, port):
        self.unit, self.server, self.name, self.dir = unit, fleet.Mender(), name, a.run / name
        self.ident = unit.make(name, "10.0.2.2")
        assert not self.server.find(device_id=self.ident), f"the server knows {name} already"
        card = self.dir / f"{name}.wic"
        self.g = two.G.Guest(a.ivx, a.image, self.dir / "run", port)
        cfg = self.g.vm.cfg
        cfg.image, cfg.kernel, cfg.name = str(card), str(a.image.with_name("bzImage-qemux86-64.bin")), name
        pack = unit.UNITS / name
        self.keys = {"mender": two.print_of(unit._public(pack / "mender.pem")), "theia": two.print_of(unit._public(pack / "theia.key")),
                     "certificate": hashlib.sha256((pack / "theia.crt").read_bytes()).hexdigest()[:16], "id": self.ident}
        assert self.has_keys() == self.keys, f"{name} at port {port} is not the unit of that pack"
        assert is_bare(self), f"{name} is not bare"
        self.told = unit.register(self.server, name) if a.by == "mender" else unit.register_gs(name)
        self.dev = self.server.find(device_id=self.ident)[0]["id"]
        cfg.append = " ".join(w for w in cfg.append.split(" ") if not w.startswith("systemd.mask=mender"))
        if a.windows:
            cfg.display = "gtk"

    def off(self):
        """Switched off as a car is, by its own system."""
        pid = pathlib.Path("/proc") / (self.dir / "pid").read_text().strip()
        assert f"-name\0{self.name}\0".encode() in (pid / "cmdline").read_bytes(), f"{pid} is not {self.name}"
        self.g.ssh("systemctl poweroff", timeout=20)
        until(f"{self.name}: switched off", lambda: not pid.exists(), 60)
        assert not pid.exists()


def is_empty(u):
    """Nothing of the application at all, and the car says so by itself; that is what the ground station compares."""
    if u.bundle() != "nothing":
        return False
    has = u.g.must("ls -d /usr/share/ivx/plugins /usr/share/nina* /usr/lib/systemd/system/ivx-system-ui.service /usr/lib/systemd/system/nina-car-core.service 2>/dev/null; true").split()
    check(f"{u.name}: empty: no shell, no Nina, no plugin", not has, has)
    said = dict(x.split("=") for x in u.g.must("/usr/share/mender/modules/v3/ivx-bundle report").split())
    check(f"{u.name}: it reports that it has nothing, and which base it is", said.get("ivx_bundle") == "nothing" and len(said.get("ivx_base_digest", "")) == 64, said)
    return True


def shell_is_up(u):
    if is_empty(u):
        return
    until(f"{u.name}: Home is shown", lambda: u.g.ssh("systemctl is-active -q ivx-system-ui && journalctl -b -u ivx-system-ui -o cat | grep -q 'home shown'")[0] == 0, 90)


def groups(u):
    """Theia's groups: how many files, how many taken."""
    out = u.g.must("ls /usr/lib/theia/tree.d | grep -c json; PATH=$PATH:/opt/theia/bin theia-tree list | grep -c '^taken'").split()
    return tuple(int(x) for x in out)


def is_bare(u):
    has = u.g.must(HAS + "; ls /usr/share/ivx/plugins 2>/dev/null; true").split()
    return check(f"{u.name}: bare: no Nina, no plugin", not has and u.g.ssh("systemctl is-active -q nina-car-core")[0] != 0, " ".join(has))


def is_whole(u, name, listed):
    has = dict(x.split() for x in u.g.must(VERSIONS).splitlines())
    wrong = {k: has.get(k) for k, v in listed.items() if has.get(k) != v}
    check(f"{u.name}: every package of {name} is there in its version", not wrong, wrong or len(listed))
    check(f"{u.name}: its bundle is {name}", u.bundle() == name)
    files, taken = groups(u)
    check(f"{u.name}: Theia runs every plugin's group", files == taken and files > 1, f"{taken} of {files}")
    check(f"{u.name}: Nina's core runs, no failed unit", u.g.ssh("systemctl is-active -q nina-car-core")[0] == 0 and not u.g.must("systemctl --failed --no-legend"))
    rights = u.g.must("ls /etc/ivx/vehicle | grep -c '[.]scope$'; ls /etc/ivx/vehicle | grep -c '^ivx-.*[.]token$'; true").split()
    check(f"{u.name}: the plugins have their rights", rights[0] == "0" and int(rights[1]) >= 5, rights)
    lacks = u.g.must("for f in $(rpm -qla | grep '^/usr/lib/tmpfiles.d/ivx-plugin-'); do sed -n 's/^d \\([^ ]*\\).*/\\1/p' $f; done | sort -u"
                     " | while read d; do [ -d $d ] || echo $d; done")
    check(f"{u.name}: and the folders they keep things in", not lacks, lacks)
    check(f"{u.name}: with its own keys and name still", u.has_keys() == u.keys)
    shell_is_up(u)


RIGHTS = """cd /etc/ivx/vehicle; for t in ivx-*.token; do echo "$t $(cut -d. -f2 $t | tr _- /+ | sed 's/$/==/' | base64 -d 2>/dev/null |
    sed -n 's/.*"scope": *"\\([^"]*\\)".*/\\1/p' | tr ' ' '\\n' | sort | sha256sum | cut -c1-12)"; done"""
KEPT = "cd /var/lib/ivx-plugin-state && find hvac navigation -type f | sort | xargs -r sha256sum"
FEEDS, GONE = "ivx-plugin-feeds", ["ivx-plugin-climate", "ivx-plugin-climate-set", "ivx-plugin-navigation"]
YAML = "/usr/share/ivx/plugins/feeds/plugin.yaml"


def looks(u):
    g = u.g
    return {"packages": dict(x.split() for x in g.must(VERSIONS).splitlines()), "rights": g.must(RIGHTS), "kept": g.must(KEPT), "bundle": u.bundle(),
            "nina": g.must("find /var/lib/nina/.config -type f 2>/dev/null | sort | xargs -r sha256sum"), "groups": groups(u)}


def four(packages, out, stem, listed, theia, qt):
    """The four bundles, of the first one's very files but for the one plugin."""
    b = two.G.Bundles(packages, out)
    b.theia, b.qt = theia, qt
    text = subprocess.run(f"rpm2cpio {b.old[FEEDS]} | cpio -i --quiet --to-stdout .{YAML}", shell=True, check=True, capture_output=True).stdout
    for letter, without, changed in (("a", [], {YAML: text + b"# a newer build, for a test\n"}), ("b", GONE, None), ("c", [], None),
                                     ("d", [], {"/usr/libexec/ivx/feeds/feeds": two.G.DIES})):
        d = out / f"{stem}{letter}"
        d.mkdir(parents=True)
        for n, f in b.old.items():
            if n not in without and not (changed and n == FEEDS):
                shutil.copy(f, d)
        if changed:
            two.G.repack.make(b.old[FEEDS], d, listed[FEEDS].rpartition("-")[2] + "." + letter, {}, changed)
        subprocess.run([str(two.G.FILES / "ivx-bundle-list"), d.name, theia, qt, str(d)], check=True, stderr=subprocess.DEVNULL)
        yield letter, d.name, b.artifact(d.name, "ivx-emu")


def updates(a, server, deploy, A, B, name, listed, theia, qt):
    still = "systemctl show -p MainPID ivx-system-ui nina-car-core theia-supervisor"
    other, first = (B.g.must(still), B.bundle()), looks(A)
    check("before: Climate or Navigation keeps something, or b and c would show nothing", bool(first["kept"]))
    made = {x[0]: x[1:] for x in four(a.packages, a.run / "bundles", name, listed, theia, qt)}
    for n, f in made.values():
        server.upload(f)

    def of(look):
        return {k: v for k, v in look["packages"].items() if k in listed}
    print("-- a: one plugin in a newer build, to", A.name, flush=True)
    deploy(A, made["a"][0])
    now = looks(A)
    check("a: the one plugin is newer and nothing else", now["packages"] == {**first["packages"], FEEDS: listed[FEEDS] + ".a"})
    check("a: rights, kept files, Nina's settings and sign-in as before", all(now[k] == first[k] for k in ("rights", "kept", "nina", "groups")))
    shell_is_up(A)
    print("-- b: Climate and Navigation gone, from", A.name, flush=True)
    deploy(A, made["b"][0])
    now = looks(A)
    check("b: both are gone, the others there", of(now) == {k: v for k, v in listed.items() if k not in GONE})
    check("b: their rights too, and only those", 0 < len(set(first["rights"].splitlines()) - set(now["rights"].splitlines())) <= 3 and
          not set(now["rights"].splitlines()) - set(first["rights"].splitlines()), len(now["rights"].splitlines()))
    check("b: Theia runs neither", now["groups"] == tuple(x - 2 for x in first["groups"]), now["groups"])
    check("b: what they kept stays", now["kept"] == first["kept"], len(now["kept"].splitlines()))
    shell_is_up(A)
    print("-- c: both again, to", A.name, flush=True)
    deploy(A, made["c"][0])
    c = looks(A)
    check("c: every package as in the first bundle", of(c) == listed)
    check("c: with their old rights, what they kept, Nina's settings and sign-in", all(c[k] == first[k] for k in ("rights", "kept", "nina", "groups")))
    shell_is_up(A)
    print("-- d: a plugin that dies, to", A.name, flush=True)
    deploy(A, made["d"][0], "failure")
    until("d: the car says its former bundle again", lambda: A.bundle() == made["c"][0], 60)
    check("d: everything is as it was", looks(A) == c)
    check(f"{A.name}: no failed unit", not A.g.must("systemctl --failed --no-legend"))
    shell_is_up(A)
    check(f"{B.name} has not noticed any of it", (B.g.must(still), B.bundle()) == other)


def reboot(u):
    was = u.g.must("cat /proc/sys/kernel/random/boot_id")
    u.g.ssh("systemctl reboot", timeout=20)

    def look():
        code, out = u.g.ssh("cat /proc/sys/kernel/random/boot_id", timeout=10)
        return code == 0 and out.strip() != was
    until(f"{u.name}: restarted", look, 120)


def refused(unit, server, a, b, folder):
    """a's key under b's name."""
    key, body = unit.UNITS / a.name / "mender.pem", folder / "asked"
    body.write_text(json.dumps({"id_data": json.dumps({"device_id": b.ident}), "pubkey": unit._public(key), "tenant_token": ""}))
    sign = base64.b64encode(two.openssl("pkeyutl", "-sign", "-rawin", "-inkey", str(key), "-in", str(body))).decode()
    try:
        r = urllib.request.Request(server.url + "/api/devices/v1/authentication/auth_requests", data=body.read_bytes(), method="POST",
                                   headers={"Content-Type": "application/json", "X-MEN-Signature": sign})
        code = urllib.request.urlopen(r, context=server.ctx, timeout=30).status
    except urllib.error.HTTPError as e:
        code = e.code
    for s in server.find(device_id=b.ident)[0]["auth_sets"]:          # the server keeps what asked: this one was ours
        if s["status"] == "pending" and two.print_of(s["pubkey"]) == a.keys["mender"]:
            server._req("DELETE", f"/api/management/v2/devauth/devices/{b.dev}/auth/{s['id']}")
    check(f"{a.name}'s key under {b.name}'s name is refused", code == 401, code)


def main():
    p = argparse.ArgumentParser()
    for n in ("ivx", "image", "run"):
        p.add_argument(n, type=pathlib.Path)
    p.add_argument("port", type=int)
    p.add_argument("names", nargs=2)
    p.add_argument("--bundle", type=pathlib.Path)
    p.add_argument("--packages", type=pathlib.Path)
    p.add_argument("--by", choices=["mender", "ground-station"], default="mender")
    p.add_argument("--windows", action="store_true")
    p.add_argument("--make-bare", action="store_true")
    p.add_argument("--updates", action="store_true")
    p.add_argument("--stand", action="store_true")
    p.add_argument("--enrol-only", action="store_true")
    a = p.parse_args()
    if not a.enrol_only and not (a.bundle and a.packages):
        p.error("--bundle and --packages, or --enrol-only")
    a.ivx, a.image, a.run, a.bundle, a.packages = (x and x.resolve() for x in (a.ivx, a.image, a.run, a.bundle, a.packages))
    assert 2272 not in (a.port, a.port + 1), "that is the owner's guest"
    assert a.stand == a.run.exists(), "RUN is there already, or with --stand is not"
    sys.path.insert(0, str(a.ivx / "integration/emu"))
    from ivxemu import fleet, unit
    server, pool = fleet.Mender(), concurrent.futures.ThreadPoolExecutor(2)
    lines = [x.split() for x in (a.packages / "bundle").read_text().splitlines()] if a.packages else []
    name, listed = next((x[1] for x in lines if x[0] == "name"), ""), {x[1]: x[2] for x in lines if x[0] == "package"}
    A, B = ((Standing if a.stand else two.Unit)(a, unit, fleet, n, a.port + i) for i, n in enumerate(a.names))

    def both(f):
        return list(pool.map(f, (A, B)))
    (a.run / "ids").write_text(f"{A.name} {A.dev}\n{B.name} {B.dev}\n")
    for u in (A, B):
        check(f"{u.name}: registered by {a.by} before its first start", True, (u.told, u.dev))
    check("nothing of the two packs is the same", not set(A.keys.values()) & set(B.keys.values()))

    def deploy(u, name=name, end="success"):
        begin, s = time.monotonic(), []
        dep = server.deploy(name, [u.dev], name=f"{name} to {u.name}")

        def ended():
            s[:] = [d["status"] for d in server.deployment_devices(dep)]
            return bool(s) and s[0] in ("success", "failure", "aborted", "already-installed", "noartifact")
        until(f"{u.name}: the deployment has an end", ended, 900)
        if not check(f"{u.name}: {name}: {end}", s == [end], f"{s} - {time.monotonic() - begin:.0f} s"):
            log = server.device_log(dep, u.dev)
            (u.dir / "deployment.log").write_text(log)
            print("\n".join(log.splitlines()[-25:]))
        print("     ", u.g.ssh("journalctl -b -u mender-updated -o cat | grep -o 'it took: .*' | tail -1")[1].strip(), flush=True)
        return dep
    try:
        print("-- both start at the same time, bare", flush=True)
        if a.stand:
            both(Standing.off)
        both(lambda u: u.g.on(fresh=not a.stand))
        if a.make_bare:
            both(two.Unit.ready)
            both(lambda u: u.g.put(two.G.FILES / "ivx-bundle", "/usr/share/mender/modules/v3/ivx-bundle", "755"))
            both(lambda u: u.g.must(MAKE_BARE.replace("HAS", HAS)))
            both(reboot)
        both(two.Unit.ready)
        both(is_bare)
        both(shell_is_up)
        if a.enrol_only:
            print("-- each with the other's key", flush=True)
            refused(unit, server, A, B, a.run)
            refused(unit, server, B, A, a.run)
            check("both go on with their own keys", all([two.print_of(s["pubkey"]) for s in server.find(device_id=u.ident)[0]["auth_sets"]] == [u.keys["mender"]] for u in (A, B)))
            return bool(two.bad)
        print("-- the first bundle, to", A.name, "alone", flush=True)
        if name not in [x["name"] for x in server.artifacts()]:
            server.upload(a.bundle)
        deps = {A.dev: deploy(A)}
        is_whole(A, name, listed)
        is_bare(B)
        print("-- then to", B.name, flush=True)
        deps[B.dev] = deploy(B)
        is_whole(B, name, listed)
        print("-- nothing is mixed", flush=True)
        for u in (A, B):
            check(f"{u.name}: its deployment names it alone", [d["id"] for d in server.deployment_devices(deps[u.dev])] == [u.dev])
        refused(unit, server, A, B, a.run)
        refused(unit, server, B, A, a.run)
        print("-- both restarted", flush=True)
        both(reboot)
        both(two.Unit.ready)
        both(lambda u: is_whole(u, name, listed))
        if a.updates:
            theia, qt = (next(x[1] for x in lines if x[0] == k) for k in ("theia", "qt"))
            updates(a, server, deploy, A, B, name, listed, theia, qt)
    finally:
        (a.run / "pids").write_text("".join(f"{u.name} {u.g.vm.proc.pid} port {u.g.port}\n" for u in (A, B) if u.g.vm.proc))
        for u in (A, B):
            if u.g.vm.proc:
                (u.dir / "pid").write_text(f"{u.g.vm.proc.pid}\n")
        if not a.windows:
            both(lambda u: u.g.vm.stop())
        print("ALL GOOD" if not two.bad and not sys.exc_info()[0] else f"{two.bad} FAILED", flush=True)
    return bool(two.bad)


if __name__ == "__main__":
    sys.exit(main())
