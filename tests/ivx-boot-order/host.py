"""The boot order of the image's units with this layer's: systemd's own analyzer, the image's version, over the image's
unit files (systemd, the shell server, the update client, ConnMan) and the layer's ivx-unit, ivx-zone, the zone's second
unit (Theia's key), the socket and service of p11-kit server for Theia's key, and Theia's supervisor with the zone's
drop-in, enabled as the image enables them.

    python3 host.py RPMS

systemd-analyze verify says an ordering cycle in words and still ends with 0, so its words are read. Every unit and
link lies inside the test's root and is resolved there (--root): an absolute link would otherwise point at the host's
own /usr/lib/systemd and hide the image's units. The control puts back what 3b had first, the shell server's socket
ordered after the zone, and the analyzer must find the cycle that took the unit's shell away; a second control orders the
zone's second unit before its first, and the analyzer must find that cycle too; a third orders p11-kit's socket after
the zone's second unit, the mistake 3b made with the shell's socket, and the analyzer must find the cycle through
sockets.target.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
LAYER = HERE.parent.parent
ZONE = LAYER / "recipes-ivx/ivx-zone/files"
sys.path.insert(0, str(HERE.parent / "ivx-engine"))
import host as engine_test   # noqa: E402  the engine test's way of finding the image's packages

ANALYZER = ("libc6", "libgcc1", "systemd", "systemd-analyze", "libsystemd-shared", "libcrypt2")
UNITS = ("systemd", "openssh-sshd", "mender-auth", "mender-update", "connman")
DROPINS = {"mender-authd.service.d": "mender-authd.conf", "sshd@.service.d": "sshd-zone.conf",
           "sshdgenkeys.service.d": "sshdgenkeys.conf"}


def unpack(rpms, names, into):
    into.mkdir(parents=True, exist_ok=True)
    for name in names:
        cpio = subprocess.run(["rpm2cpio", engine_test.package([rpms], name)], check=True, capture_output=True).stdout
        subprocess.run(["cpio", "-idmu", "--quiet"], cwd=into, input=cpio, check=True, stderr=subprocess.DEVNULL)


def unit_root(rpms, at, socket_after_zone=False, theia_before_zone=False, p11_socket_after_zone=False, cert_before_theia=False):
    """the image's units and the layer's, with their drop-ins and the image's enabling, under one root"""
    r = at / ("root-control" if socket_after_zone else "root-theia-control" if theia_before_zone
              else "root-p11-control" if p11_socket_after_zone else "root-cert-control" if cert_before_theia else "root")
    unpack(rpms, UNITS, r)
    u = r / "usr/lib/systemd/system"
    shutil.copy(LAYER / "recipes-ivx/ivx-unit/files/ivx-unit.service", u)
    service = (ZONE / "ivx-zone.service").read_text()
    if socket_after_zone:
        service = service.replace("Before=mender-authd.service", "Before=sshd.socket mender-authd.service")
        (u / "sshd.socket.d").mkdir()
        shutil.copy(ZONE / "sshd-zone.conf", u / "sshd.socket.d/ivx-zone.conf")
    (u / "ivx-zone.service").write_text(service)
    for d, f in DROPINS.items():
        (u / d).mkdir(exist_ok=True)
        shutil.copy(ZONE / f, u / d / "ivx-zone.conf")
    theia = (ZONE / "ivx-zone-theia.service").read_text()
    if theia_before_zone:
        theia = theia.replace("Before=theia-supervisor.service", "Before=theia-supervisor.service ivx-zone.service")
    (u / "ivx-zone-theia.service").write_text(theia)
    shutil.copy(LAYER / "recipes-theia/theia-rig/files/theia-supervisor.service", u)
    p11 = (ZONE / "p11-kit-theia.socket").read_text()
    if p11_socket_after_zone:
        p11 = p11.replace("[Unit]\n", "[Unit]\nAfter=ivx-zone-theia.service\n")
    (u / "p11-kit-theia.socket").write_text(p11)
    shutil.copy(ZONE / "p11-kit-theia.service", u)
    shutil.copy(ZONE / "ivx-zone-theia-cert.path", u)
    (r / "usr/libexec/ivx").mkdir(parents=True, exist_ok=True)       # verifying a unit by name looks at its program too
    shutil.copy(ZONE / "ivx-zone", r / "usr/libexec/ivx/ivx-zone")
    (r / "usr/libexec/ivx/ivx-zone").chmod(0o755)
    cert = (ZONE / "ivx-zone-theia-cert.service").read_text()
    if cert_before_theia:
        cert = cert.replace("After=ivx-zone-theia.service", "After=ivx-zone-theia.service\nBefore=ivx-zone.service")
    (u / "ivx-zone-theia-cert.service").write_text(cert)
    (u / "theia-supervisor.service.d").mkdir()
    shutil.copy(ZONE / "theia-supervisor-zone.conf", u / "theia-supervisor.service.d/ivx-zone.conf")
    e = r / "etc/systemd/system"
    for target, names in (("multi-user.target.wants", ("ivx-unit.service", "ivx-zone.service", "mender-authd.service",
                                                       "mender-updated.service", "ivx-zone-theia.service",
                                                       "theia-supervisor.service")),
                          ("sockets.target.wants", ("sshd.socket", "p11-kit-theia.socket")),
                          ("paths.target.wants", ("ivx-zone-theia-cert.path",))):
        (e / target).mkdir(parents=True, exist_ok=True)
        for n in names:
            (e / target / n).symlink_to(f"../../../../usr/lib/systemd/system/{n}")      # relative: inside the root
    (e / "default.target").symlink_to("../../../usr/lib/systemd/system/multi-user.target")
    return r


def main():
    rpms = pathlib.Path(sys.argv[1]).resolve()
    wrong = 0

    def check(what, good, said=""):
        nonlocal wrong
        wrong += not good
        print(("PASS " if good else "FAIL ") + what + ("" if good else ": " + " ".join(str(said).split())[-500:]), flush=True)

    with tempfile.TemporaryDirectory() as tmp:
        at = pathlib.Path(tmp)
        tool = at / "analyzer"
        unpack(rpms, ANALYZER, tool)
        lib = tool / "usr/lib"
        analyze = [lib / "ld-linux-x86-64.so.2", "--library-path", f"{lib}:{lib}/systemd", tool / "usr/bin/systemd-analyze"]
        version = subprocess.run([*analyze, "--version"], capture_output=True, text=True).stdout.split("\n")[0]
        print(f"{version}, the image's own")

        def verify(root, unit="default.target"):
            done = subprocess.run([*analyze, f"--root={root}", "verify", "--man=no", unit],
                                  capture_output=True, text=True, env={"PATH": os.environ["PATH"], "SYSTEMD_LOG_COLOR": "0"})
            return done.stdout + done.stderr

        root = unit_root(rpms, at)
        u = root / "usr/lib/systemd/system"
        check("the image's sshd.socket and sshd@.service are in the root, with the zone's drop-in on sshd@ only",
              (u / "sshd.socket").exists() and (u / "sshd@.service.d/ivx-zone.conf").exists() and not (u / "sshd.socket.d").exists())
        said = verify(root)
        check("the zone's second unit, p11-kit's socket and service, and Theia's supervisor with the zone's drop-in are in the root",
              (u / "ivx-zone-theia.service").exists() and (u / "theia-supervisor.service.d/ivx-zone.conf").exists()
              and (u / "p11-kit-theia.socket").exists() and (u / "p11-kit-theia.service").exists())
        check("no ordering cycle from the default target, with ivx-unit, ivx-zone, its second unit and Theia enabled",
              "ordering cycle" not in said,
              [x for x in said.splitlines() if "cycle" in x or "deleted" in x])
        check("no job is deleted to break a cycle", "deleted to break" not in said, said)
        check("ivx-zone's unit loads without a complaint", "ivx-zone" not in said,
              [x for x in said.splitlines() if "ivx-zone" in x])
        check("p11-kit's socket and service for Theia's key load without a complaint", "p11-kit-theia" not in said,
              [x for x in said.splitlines() if "p11-kit-theia" in x])
        check("the path unit for Theia's certificate and its service are in the root, enabled, and load without a complaint",
              (u / "ivx-zone-theia-cert.path").exists() and (root / "etc/systemd/system/paths.target.wants/ivx-zone-theia-cert.path").exists()
              and "theia-cert" not in said, [x for x in said.splitlines() if "theia-cert" in x])
        said = verify(root, "ivx-zone-theia-cert.service")       # what the path unit starts: its own transaction, after boot or during it
        check("the certificate's service, started by its path unit: no ordering cycle, no complaint", "cycle" not in said and "theia-cert" not in said,
              said)

        said = verify(unit_root(rpms, at, cert_before_theia=True), "ivx-zone-theia-cert.service")
        check("control: with the certificate's service before the zone's first unit, the analyzer finds the cycle",
              "ordering cycle" in said and "ivx-zone-theia-cert.service" in said, said)

        said = verify(unit_root(rpms, at, theia_before_zone=True))
        check("control: with the zone's second unit ordered before its first, the analyzer finds that cycle",
              "ordering cycle" in said and "ivx-zone-theia.service" in said, said)

        said = verify(unit_root(rpms, at, p11_socket_after_zone=True))
        check("control: with p11-kit's socket after the zone's second unit, the analyzer finds the cycle through sockets.target",
              "ordering cycle" in said and "p11-kit-theia.socket" in said and "sockets.target" in said, said)

        said = verify(unit_root(rpms, at, socket_after_zone=True))
        check("control: with the shell server's socket after the zone, the analyzer finds the cycle through sockets.target",
              "ordering cycle" in said and "sshd.socket" in said and "sockets.target" in said, said)
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
