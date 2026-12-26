"""Theia's key served to com (3a, step 2): the zone's two units as root, then p11-kit server started as its socket and
service units say, with real users, in a throw-away container made of the image's own packages.

    python3 server.py RPMS

RPMS is the folder of the built x86-64 packages (tmp/deploy/rpm/corei7_64). A host test cannot show a uid check: an
unprivileged namespace maps one uid only. So the image's programs (SoftHSM2, pkcs11-provider, p11-kit, OpenSSL,
ssh-keygen, busybox) are unpacked into a tree, the layer's files are laid where the recipe installs them, and the tree
runs as a container with no network, a memory bound and four users: root, theia (com's), ivx-zone (the zone's) and
other. A small stand-in makes the socket as the socket unit does and starts the service's own ExecStart as its User.
The container and its image are removed at the end. It needs docker, a C compiler, rpm2cpio and cpio.
"""
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
LAYER = HERE.parent.parent
FILES = LAYER / "recipes-ivx/ivx-zone/files"
sys.path.insert(0, str(HERE.parent / "ivx-engine"))
import host as engine_test   # noqa: E402  the engine test's way of finding the image's packages

PACKAGES = (*engine_test.ENGINE, *engine_test.BASE, "openssh-keygen", "busybox", "coreutils", "libselinux1", "libpcre2",
            "libtasn1-6", "libattr1", "libacl1", "libcap", "p11-kit-dev")
APPLETS = ("sh", "cat", "head", "od", "tr", "mv", "cp", "rm", "mkdir", "chmod", "chown", "sed", "grep", "sort", "paste",
           "printf", "ls", "stat", "find", "kill", "sleep", "echo", "test", "[")
UNIT = "0b8f6c1e-2a4d-4c3b-9e7f-1a2b3c4d5e6f"     # a made-up device id
USERS = (("root", 0, "/root"), ("theia", 910, "/opt/theia"), ("ivx-zone", 912, "/security-zone"), ("other", 1502, "/tmp"))
PIN = "/security-zone/principals/theia/pin"


def unit_file(path):
    """a systemd unit file's keys; a key said twice keeps both values, space-separated"""
    keys = {}
    for line in path.read_text().splitlines() if path.exists() else ():
        if "=" in line and not line.startswith(("#", "[")):
            k, v = line.split("=", 1)
            keys[k.strip()] = (keys[k.strip()] + " " + v.strip()) if k.strip() in keys else v.strip()
    return keys


def main():
    rpms = pathlib.Path(sys.argv[1]).resolve()
    for tool in ("docker", "cc", "rpm2cpio", "cpio", "openssl"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is not here: nothing was tested")
    wrong = 0

    def check(what, good, said=""):
        nonlocal wrong
        wrong += not good
        print(("PASS " if good else "FAIL ") + what + ("" if good else ": " + " ".join(str(said).split())[-500:]), flush=True)
        return good

    name = f"ivx-zone-server-test-{os.getpid()}"
    with tempfile.TemporaryDirectory() as tmp:
        at = pathlib.Path(tmp)
        root = at / "root"
        root.mkdir()
        for p in PACKAGES:
            cpio = subprocess.run(["rpm2cpio", engine_test.package([rpms], p)], check=True, capture_output=True).stdout
            subprocess.run(["cpio", "-idmu", "--quiet"], cwd=root, input=cpio, check=True, stderr=subprocess.DEVNULL)
        for link, to in (("bin", "usr/bin"), ("lib", "usr/lib"), ("sbin", "usr/sbin")):
            if not (root / link).exists():
                (root / link).symlink_to(to)
        for a in APPLETS:      # as the image's alternatives link them: coreutils' own where the recipe needs it, else busybox
            if not (root / "usr/bin" / a).exists() and not (root / "usr/sbin" / a).exists():
                (root / "usr/bin" / a).symlink_to(f"{a}.coreutils" if (root / f"usr/bin/{a}.coreutils").exists() else "busybox.nosuid")
        for d in ("etc", "run", "tmp", "root"):
            (root / d).mkdir(exist_ok=True)
        (root / "tmp").chmod(0o1777)
        (root / "etc/passwd").write_text("".join(f"{n}:x:{i}:{i}::{h}:/bin/sh\n" for n, i, h in USERS))
        (root / "etc/group").write_text("".join(f"{n}:x:{i}:\n" for n, i, _ in USERS))

        # the layer's files where the recipe installs them; the programs built for the image's loader
        cc = ["cc", "-O2", "-Wall", "-Werror", "-I", str(root / "usr/include/p11-kit-1"),
              "-Wl,--dynamic-linker=/usr/lib/ld-linux-x86-64.so.2"]
        for out, src, libs in (("usr/libexec/ivx/ivx-zone-token", FILES / "ivx-zone-token.c", ["-ldl"]),
                               ("usr/libexec/ivx-test/device-attrs", HERE / "device-attrs.c", ["-ldl"]),
                               ("usr/libexec/ivx-test/socket-unit", HERE / "socket-unit.c", [])):
            (root / out).parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([*cc, "-o", root / out, src, *libs], check=True)
        shutil.copy(FILES / "ivx-zone", root / "usr/libexec/ivx/ivx-zone")
        (root / "usr/libexec/ivx/ivx-zone").chmod(0o755)
        (root / "etc/ivx/zone").mkdir(parents=True)
        for cnf in ("openssl-mender-auth.cnf", "openssl-theia.cnf", "openssl-com.cnf"):
            if (FILES / cnf).exists():
                (root / "etc/ivx/zone" / cnf).write_text((FILES / cnf).read_text().replace("@LIBDIR@", "/usr/lib"))
        trust = root / "usr/share/ivx/trust"
        (trust / "release").mkdir(parents=True)
        plain = {"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"}
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
                        at / "ca.key", "-subj", "/CN=a fleet CA", "-days", "1", "-out", trust / "fleet-ca.crt"],
                       env=plain, check=True, capture_output=True)
        for k in ("release", "spare"):
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", at / f"{k}.key"],
                           env=plain, check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", at / f"{k}.key", "-pubout", "-out", trust / f"release/{k}.pem"],
                           env=plain, check=True, capture_output=True)
        ident = root / "usr/share/mender/identity/mender-device-identity"
        ident.parent.mkdir(parents=True)
        ident.write_text(f"#!/bin/sh\necho device_id={UNIT}\n")
        ident.chmod(0o755)

        tar = subprocess.Popen(["tar", "-C", root, "-c", "."], stdout=subprocess.PIPE)
        subprocess.run(["docker", "import", "-", f"{name}:1"], stdin=tar.stdout, check=True, capture_output=True)
        tar.wait()
        try:
            subprocess.run(["docker", "run", "-d", "--name", name, "--network", "none", "--memory", "512m", f"{name}:1",
                            "/usr/bin/busybox.nosuid", "sleep", "1800"], check=True, capture_output=True)

            def x(user, *cmd, env=(), detach=False, stdin=None):
                e = [a for kv in env for a in ("-e", kv)]
                done = subprocess.run(["docker", "exec", *(["-d"] if detach else []), *(["-i"] if stdin is not None else []),
                                       "--user", str(user), *e, name, *cmd], input=stdin, capture_output=True, text=True,
                                      timeout=120)
                return done.returncode, done.stdout + done.stderr

            # --- the zone's two units, as root, with real owners
            code, said = x(0, "/usr/libexec/ivx/ivx-zone")
            check("the zone's first unit, as root", code == 0, said)
            code, said = x(0, "/usr/libexec/ivx/ivx-zone", "theia")
            if not check("the zone's second unit (Theia's key), as root", code == 0, said):
                print(f"{wrong} WRONG")
                return 1
            want = {"/security-zone/tokens/theia": "ivx-zone:ivx-zone 700", "/security-zone/tokens/theia/store": "ivx-zone:ivx-zone 700",
                    "/security-zone/tokens/theia/softhsm2.conf": "ivx-zone:ivx-zone 600",
                    "/security-zone/principals/theia": "theia:theia 500", PIN: "theia:theia 400"}
            code, said = x(0, "stat", "-c", "%n %U:%G %a", *want)
            got = dict(line.split(" ", 1) for line in said.splitlines() if " " in line)
            check("the owners are real: the store the zone's user's, the PIN file and its folder theia's",
                  all(got.get(p) == m for p, m in want.items()), said)
            code, said = x(0, "find", "/security-zone/tokens/theia", "!", "-user", "ivx-zone")
            check("everything in Theia's store is the zone's user's", code == 0 and not said.strip(), said)

            # --- the socket and the service, as their unit files say
            sock = unit_file(FILES / "p11-kit-theia.socket")
            svc = unit_file(FILES / "p11-kit-theia.service")
            path = sock.get("ListenStream", "")
            check("the socket unit: ivx-zone's, group theia, 0660, in /run",
                  path.startswith("/run/") and sock.get("SocketUser") == "ivx-zone" and sock.get("SocketGroup") == "theia"
                  and sock.get("SocketMode") == "0660", sock)
            argv = shlex.split(svc.get("ExecStart", "true"))
            n = argv[argv.index("-n") + 1] if "-n" in argv else ""
            check("the service: as the zone's user, only theia's uid, only the token theia of SoftHSM2, after Theia's key",
                  svc.get("User") == "ivx-zone" and svc.get("Group") == "ivx-zone" and argv[:2] == ["/usr/bin/p11-kit", "server"]
                  and "-f" in argv and argv[argv.index("--user") + 1] == "theia" if "--user" in argv else False, svc)
            check("... serving the token theia of SoftHSM2, with Theia's store, after the zone's second unit",
                  "--provider" in argv and argv[argv.index("--provider") + 1] == "/usr/lib/softhsm/libsofthsm2.so"
                  and argv[-1] == "pkcs11:token=theia" and "SOFTHSM2_CONF=/security-zone/tokens/theia/softhsm2.conf" in
                  svc.get("Environment", "") and "ivx-zone-theia.service" in svc.get("Requires", "")
                  and "ivx-zone-theia.service" in svc.get("After", ""), svc)
            check("... its -n names a path that is not the socket (p11-kit server's code removes the path named by -n)",
                  n.startswith("/") and n != path, argv)
            envs = [v for v in shlex.split(svc.get("Environment", ""))]

            def serve(at_path, mode, args=None):
                x(0, "/usr/libexec/ivx-test/socket-unit", at_path, mode, sock.get("SocketUser", "ivx-zone"),
                  sock.get("SocketGroup", "theia"), svc.get("User", "ivx-zone"), svc.get("Group", "ivx-zone"),
                  *(args or argv), env=envs, detach=True)
                time.sleep(2)
            if path:
                serve(path, sock.get("SocketMode", "0660"))
            code, said = x(0, "stat", "-c", "%U:%G %a", path or "/none")
            check("the socket as systemd makes it: ivx-zone:theia 660", said.strip() == "ivx-zone:theia 660", said)

            def attrs(user, pin=PIN, at_path=path):
                return x(user, "/usr/libexec/ivx-test/device-attrs", "/usr/lib/pkcs11/p11-kit-client.so", "theia", "device", pin,
                         env=[f"P11_KIT_SERVER_ADDRESS=unix:path={at_path}"])[1]
            said = attrs("theia")
            check("theia, through the socket, with its PIN: the key is there, private, sensitive, not extractable",
                  "private n=1 private=1 sensitive=1 extractable=0" in said and "public n=1" in said, said)
            check("theia, logged in through the socket: the key's value is refused", "value refused" in said, said)

            # com's TLS: the fleet's CA signs the zone's request; s_server as theia with com's OpenSSL configuration
            subprocess.run(["docker", "cp", f"{name}:/security-zone/certs/device.csr", at / "device.csr"], check=True,
                           capture_output=True)
            subprocess.run(["openssl", "x509", "-req", "-in", at / "device.csr", "-CA", trust / "fleet-ca.crt", "-CAkey",
                            at / "ca.key", "-days", "1", "-out", at / "device.crt"], env=plain, check=True, capture_output=True)
            subprocess.run(["docker", "cp", at / "device.crt", f"{name}:/tmp/device.crt"], check=True, capture_output=True)
            x(0, "chmod", "0644", "/tmp/device.crt")
            com = [f"OPENSSL_CONF=/etc/ivx/zone/openssl-com.cnf", f"P11_KIT_SERVER_ADDRESS=unix:path={path}"]

            def tls(port, env):
                x("theia", "openssl", "s_server", "-accept", f"127.0.0.1:{port}", "-naccept", "1", "-www", "-cert", "/tmp/device.crt",
                  "-key", "/security-zone/certs/device.uri.pem", env=env, detach=True)
                time.sleep(2)
                return x("other", "openssl", "s_client", "-connect", f"127.0.0.1:{port}", "-CAfile",
                         "/security-zone/trust/fleet-ca.crt", "-verify_return_error", env=["OPENSSL_CONF=/dev/null"], stdin="")[1]
            said = tls(4431, com)
            check("com's TLS as theia: openssl-com.cnf, the socket, certs/device.uri.pem as the key: TLSv1.3, verify 0",
                  "Verify return code: 0 (ok)" in said and "TLSv1.3" in said, said[-400:])
            said = tls(4432, ["OPENSSL_CONF=/etc/ivx/zone/openssl-com.cnf", "P11_KIT_SERVER_ADDRESS=unix:path=/run/none.sock"])
            check("control: com's configuration without the server's socket serves nothing", "Verify return code: 0" not in said,
                  said[-300:])

            # --- who else gets in
            x(0, "cp", PIN, "/tmp/pin-copy")
            x(0, "chown", "other:other", "/tmp/pin-copy")
            said = attrs("other", "/tmp/pin-copy")
            check("other, with a copy of the PIN: the socket's mode keeps it out", "private n=" not in said, said)
            if path:
                serve("/run/ivx-zone/open.sock", "0666")
            said = attrs("other", "/tmp/pin-copy", "/run/ivx-zone/open.sock")
            check("other, with a copy of the PIN, on a socket open to all (0666): the server's uid check refuses it",
                  "private n=" not in said, said)
            said = attrs("theia", PIN, "/run/ivx-zone/open.sock")
            check("control: theia on that open socket is served", "private n=1" in said, said)
            said = attrs("ivx-zone", "/tmp/pin-copy", "/run/ivx-zone/open.sock")
            check("the zone's own user, on that open socket: refused too (only theia)", "private n=" not in said, said)
            code, said = x("theia", "/usr/libexec/ivx-test/device-attrs", "/usr/lib/softhsm/libsofthsm2.so", "theia", "device", PIN,
                           env=["SOFTHSM2_CONF=/security-zone/tokens/theia/softhsm2.conf"])
            check("theia, with its PIN, directly through SoftHSM2 (no socket): no key", "private n=" not in said, said)
            code, said = x("theia", "ls", "/security-zone/tokens/theia")
            check("theia cannot list Theia's store", code != 0, said)
            code, said = x("theia", "cat", "/security-zone/tokens/mender-auth/pin")
            check("theia cannot read the update client's PIN", code != 0, said)
            code, said = x("other", "cat", PIN)
            check("other cannot read com's PIN", code != 0, said)

            # --- the socket outlives its server. Two guards: -n is not the socket (p11-kit server's code removes the path named
            # by -n at the end of its loop), and the server's user cannot write the socket's folder. Measured: on SIGTERM
            # 0.26.5 leaves even a socket named by -n in a folder it may write; the guards cover the other ways it ends.
            code, said = x(0, "stat", "-c", "%U:%G %a", "/run/ivx-zone")
            check("the socket's folder is root's, 0755: the server's user cannot remove the socket", said.strip() == "root:root 755", said)
            # the pattern does not match its own shell's command line
            servers = "for p in /proc/[0-9]*; do grep -q 'pkcs11:token=thei[a]' $p/cmdline 2>/dev/null && echo ${p#/proc/}; done"
            pids = x(0, "sh", "-c", servers)[1].split()
            check("two servers run (the unit's socket, the open one)", len(pids) == 2, pids)
            killed = x(0, "kill", "-TERM", *pids)
            time.sleep(2)
            left = x(0, "sh", "-c", servers)[1].split()
            states = x(0, "sh", "-c", "for p in " + " ".join(left) + "; do grep -E '^(Name|State|SigBlk|SigCgt)' /proc/$p/status"
                       " | tr '\\n' ' '; tr '\\0' ' ' < /proc/$p/cmdline; echo; done")[1] if left else ""
            check("... and all have ended on SIGTERM", not left, [killed, states])
            code, said = x(0, "ls", path or "/none")
            check("the server ended: the unit's socket is still there for the next start", code == 0, said)
        finally:
            if os.environ.get("IVX_ZONE_TEST_KEEP"):        # to look into a failure: the container stays, named here
                print(f"kept: container {name}")
            else:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True)
                subprocess.run(["docker", "rmi", "-f", f"{name}:1"], capture_output=True)
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
