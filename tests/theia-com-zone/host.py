"""com serves gRPC with Theia's key in the security zone: the environment that com's entry in the executor tree gets
(theia-rig's com-zone-env.py), a gRPC server built against the image's own grpc doing what com's file mode does
(services/com/impl/com_tls.hpp, make_server_creds mode 2), the zone's key reached through the zone's p11-kit server, and a
gRPC client of the fleet that connects to it.

    python3 host.py RPMS EXECUTOR_JSON

RPMS: the built x86-64 packages (tmp/deploy/rpm/corei7_64). EXECUTOR_JSON: the rig's executor tree as Theia's dist has it
(theia-dist/manifest/master/config/executor.json). CROSS (environment): the build's tmp/sysroots-components/x86_64, for its
g++ and binutils; COM (environment): the folder of an unpacked theia-services and theia-runtime (it has opt/theia/bin/com): com itself is
started ten times with the zone's key too, in a network of its own, and each of its three servers must take the fleet's caller; IVX_ZONE_GROUND_STATION and IVX_ZONE_VAULT_PYTHON as in tests/ivx-zone. No root, no guest; it needs
rpm2cpio and cpio.
"""
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
LAYER = HERE.parent.parent
RIG = LAYER / "recipes-theia/theia-rig"
ZONE_FILES = LAYER / "recipes-ivx/ivx-zone/files"
UNIT = "0b8f6c1e-2a4d-4c3b-9e7f-1a2b3c4d5e6f"     # a made-up device id
# what the gRPC server is built with and runs on, of the image (the zone test's Image brings the engine and OpenSSL)
GRPC = ("libc6-dev", "libgcc-s-dev", "libstdc++-dev", "linux-libc-headers-dev", "libz-dev", "grpc", "grpc-dev", "abseil-cpp",
        "abseil-cpp-dev", "protobuf", "protobuf-dev", "libprotobuf-lite33.6.0", "libcares2", "libcares-dev", "libre2-11", "libre2-dev",
        "libtasn1-6")     # and p11-kit's server

spec = importlib.util.spec_from_file_location("zone_test", HERE.parent / "ivx-zone/host.py")
zone_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(zone_test)
engine_test = zone_test.engine_test

bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("PASS" if ok else "FAIL", what, "" if ok else " ".join(str(more).split())[-500:], flush=True)


def com_entries(tree):
    return [e for e in _walk(tree) if e.get("name") == "com" and "start_cmd" in e]


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


STARTS = 10
PORTS = {"THEIA_COM_LISTEN": 7700, "THEIA_COM_TRACE_LISTEN": 7710, "THEIA_COM_LOG_LISTEN": 7711}


def real_com(root, lib, tree, grpc_bin, com_env, ca, op, stranger, at):
    """com's own program, with the image's libraries and the environment that the tree gives it, in a network of its own."""
    com = [lib / "ld-linux-x86-64.so.2", "--library-path", f"{tree}/opt/theia/lib:{lib}", tree / "opt/theia/bin/com"]

    def start(n, e, who, wait=12):
        log = at / f"com-{n}.log"
        calls = "; ".join(f"echo {port} $({' '.join(map(str, [*grpc_bin, 'client', port, ca, *who]))} 2>&1 | tail -1)" for port in PORTS.values())
        ready = " && ".join(f"grep -q ':{port:04X} 00000000:0000 0A' /proc/net/tcp" for port in PORTS.values())
        script = (f"ip link set lo up; {' '.join(map(str, com))} > {log} 2>&1 & c=$!; i=0; while [ $i -lt {wait * 10} ] && ! {{ {ready}; }}; do sleep 0.1; i=$((i + 1)); done; "
                  f"echo after $i; unset OPENSSL_CONF P11_KIT_SERVER_ADDRESS; export OPENSSL_CONF=/dev/null; {calls}; kill -9 $c")
        said = subprocess.run(["unshare", "-rn", "sh", "-c", script], env=e | {k: f"127.0.0.1:{v}" for k, v in PORTS.items()}, capture_output=True, text=True, timeout=120)
        return said.stdout + said.stderr, log.read_text(errors="replace")

    good, slow, first = 0, [], ""
    for n in range(STARTS):
        said, log = start(n, com_env(), op)
        ok = all(re.search(rf"^{port} READY", said, re.M) for port in PORTS.values())
        good += ok
        slow += [x for x in log.splitlines() if "Invalid private key" in x or "not usable" in x or "retrying" in x]
        first = first or ("" if ok else said + log[-1500:])
    print(f"NOTE com's retries in {STARTS} starts: {len(slow)}", *slow[:4], sep="\n     ", flush=True)
    check(f"com itself, {STARTS} starts with the zone's key: its three servers each take a caller of the fleet ({good})", good == STARTS, first)
    said, log = start("stranger", com_env(), stranger)
    check("control: com itself takes no caller of another fleet", all(re.search(rf"^{port} NOT READY", said, re.M) for port in PORTS.values()), said + log[-600:])
    said, log = start("nokey", com_env(drop=("P11_KIT_SERVER_ADDRESS",)), op, wait=8)
    check("control: com itself without the way to the key serves nothing", not re.search(r"^[0-9]+ READY", said, re.M), said + log[-600:])


def main():
    rpms, executor = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    cross = pathlib.Path(os.environ.get("CROSS", rpms.parents[2] / "sysroots-components/x86_64"))
    plain = {"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"}
    with tempfile.TemporaryDirectory() as tmp:
        at = pathlib.Path(tmp)

        # --- com's entry in the executor tree
        script = RIG.parent.parent / "scripts/com-zone-env.py"
        ex = at / "executor.json"
        shutil.copy(executor, ex)
        done = subprocess.run([sys.executable, script, ex], capture_output=True, text=True)
        before, after = json.loads(executor.read_text()), json.loads(ex.read_text())
        com = com_entries(after)
        want = {"THEIA_COM_TLS_KEY": "/security-zone/certs/device.uri.pem", "THEIA_COM_TLS_CERT": "/security-zone/certs/device.crt",
                "THEIA_COM_TLS_CA": "/security-zone/trust/fleet-ca.crt", "THEIA_COM_TLS_REQUIRED": "1",
                "OPENSSL_CONF": "/etc/ivx/zone/openssl-com.cnf", "P11_KIT_SERVER_ADDRESS": "unix:path=/run/ivx-zone/theia.sock"}
        env = com[0].get("env", {}) if len(com) == 1 else {}
        check("com's entry: the zone's key, certificate and CA, mutual TLS required, OpenSSL and p11-kit for com alone",
              done.returncode == 0 and all(env.get(k) == v for k, v in want.items()), (done.stderr, env))
        check("com's entry keeps what it had (its logger, its level)", all(env.get(k) == v for k, v in com_entries(before)[0]["env"].items()))
        check("com waits for the zone's key and certificate, and no other child does",
              [e["name"] for e in _walk(after) if "needs_path" in e] == ["com"] and com[0]["needs_path"] == [want["THEIA_COM_TLS_KEY"], want["THEIA_COM_TLS_CERT"]])
        for e in com_entries(after):
            del e["needs_path"]
            e["env"] = {k: v for k, v in e["env"].items() if k not in want}
        check("nothing but com's entry is changed", after == before)
        once = ex.read_text()
        subprocess.run([sys.executable, script, ex], check=True)
        check("run twice: the same tree", ex.read_text() == once)
        others = [e for e in _walk(json.loads(once)) if "start_cmd" in e and e.get("name") != "com"]
        check("no other process of the tree gets the zone's key or its OpenSSL", others and not any(
            k in e.get("env", {}) for e in others for k in want), [e["name"] for e in others if any(k in e.get("env", {}) for k in want)])
        for what, tree in (("no entry named com", {"name": "x", "children": [{"name": "log", "start_cmd": ["bin/log"]}]}),
                           ("two entries named com", {"name": "x", "children": [{"name": "com", "start_cmd": ["a"]}, {"name": "com", "start_cmd": ["b"]}]})):
            f = at / "odd.json"
            f.write_text(json.dumps(tree))
            done = subprocess.run([sys.executable, script, f], capture_output=True, text=True)
            check(f"refused, nothing changed: {what}", done.returncode != 0 and json.loads(f.read_text()) == tree, done.stderr)
        recipe = (RIG / "theia-rig_0.3.bb").read_text()
        check("theia-rig runs it on the installed tree, and lays no /etc/theia/pki any more",
              "python3 ${COM_ZONE_ENV} $t/config/executor.json" in recipe and "/../../scripts/com-zone-env.py" in recipe and "theia/pki" not in recipe)
        unit = (RIG / "files/theia-supervisor.service").read_text()
        said = [x for x in unit.splitlines() if not x.startswith("#")]
        check("Theia's supervisor waits for no certificate and no etcd: IVX's services are its children too",
              not any(x.startswith("Condition") or "etcdctl" in x for x in said) and "LimitRTPRIO=88" in said, unit)
        users = RIG.parent.parent / "scripts/child-users.py"
        tree = json.loads(ex.read_text())
        done = subprocess.run([sys.executable, users, ex, "nina", "ivx-phone"], capture_output=True, text=True)
        check("the tree's root names who a child may be, and nothing else of it is changed",
              done.returncode == 0 and json.loads(ex.read_text()) == tree | {"child_users": ["nina", "ivx-phone"]}, done.stderr)
        for what, more in (("root", ["root"]), ("no name", ["Nina x"]), ("a second time", ["nina"])):
            ex.write_text(json.dumps(tree | ({"child_users": []} if what == "a second time" else {})))
            was = ex.read_text()
            done = subprocess.run([sys.executable, users, ex, *more], capture_output=True, text=True)
            check(f"refused, nothing changed: a child's user, {what}", done.returncode != 0 and ex.read_text() == was, done.stderr)
        less = RIG.parent.parent / "scripts/without-service.py"
        ex.write_text(json.dumps(tree))
        done = subprocess.run([sys.executable, less, ex, "rds"], capture_output=True, text=True)
        now, names = json.loads(ex.read_text()), lambda x: [e["name"] for e in _walk(x) if "start_cmd" in e]
        check("rds is no service of the car's, and all others are", done.returncode == 0 and sorted([*names(now), "rds"]) == sorted(names(tree)), (done.stderr, names(now)))
        was = ex.read_text()
        done = subprocess.run([sys.executable, less, ex, "rds"], capture_output=True, text=True)
        check("refused, nothing changed: a service that is not there", done.returncode != 0 and ex.read_text() == was, done.stderr)
        check("theia-rig takes it out of the installed tree", "python3 ${WITHOUT_SERVICE} $t/config/executor.json rds" in recipe)
        ex.write_text(json.dumps(tree))
        check("theia-rig runs it on the installed tree", "python3 ${CHILD_USERS} $t/config/executor.json ${IVX_CHILD_USERS}" in recipe)

        # --- the image's programs, and the gRPC server built against the image's grpc
        img = zone_test.Image(at, rpms)
        root, lib = img.root, img.root / "usr/lib"
        absl_rpms = sorted(f for f in rpms.glob("libabsl-*.rpm") if not re.search(r"-(dbg|dev|src|staticdev)-", f.name))
        for rpm in [engine_test.package([rpms], name) for name in GRPC] + absl_rpms:
            cpio = subprocess.run(["rpm2cpio", rpm], check=True, capture_output=True).stdout
            subprocess.run(["cpio", "-idmu", "--quiet"], cwd=root, input=cpio, check=True)
        gxx = cross / "gcc-cross-x86_64/usr/bin/x86_64-agl-linux/x86_64-agl-linux-g++"
        binutils = cross / "binutils-cross-x86_64/usr/bin/x86_64-agl-linux"
        if not gxx.exists():
            sys.exit(f"no cross g++ at {gxx} (CROSS names the build's sysroots-components/x86_64): nothing was tested")
        short = at / "xbin"
        short.mkdir()
        for t in ("ld", "as"):
            (short / t).symlink_to(binutils / f"x86_64-agl-linux-{t}")
        absl = [f"-l{p.name[3:-3]}" for p in sorted(lib.glob("libabsl_*.so"))]
        subprocess.run([gxx, f"--sysroot={root}", f"-B{short}/", "-std=c++17", "-O1", "-o", at / "zone-grpc.bin", HERE / "zone-grpc.cc",
                        "-lgrpc++", "-lgrpc", "-lgpr", "-lprotobuf", *absl, "-lssl", "-lcrypto", "-Wl,--allow-shlib-undefined"], check=True)
        grpc_bin = [lib / "ld-linux-x86-64.so.2", "--library-path", lib, at / "zone-grpc.bin"]

        # --- a unit's zone: its first unit, Theia's key, a certificate of the fleet's vault laid and checked
        r = at / "unit"
        t = r / "usr/share/ivx/trust"
        (t / "release").mkdir(parents=True)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", r / "ca.key",
                        "-subj", "/CN=a fleet CA/O=perotheia fleet", "-days", "1", "-out", t / "fleet-ca.crt"], env=plain, check=True, capture_output=True)
        for k in ("release", "spare"):
            subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", r / f"{k}.key"],
                           env=plain, check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", r / f"{k}.key", "-pubout", "-out", t / f"release/{k}.pem"], env=plain, check=True, capture_output=True)
        (r / "identity").write_text("#!/bin/sh\necho device_id=" + UNIT + "\n")
        (r / "identity").chmod(0o755)
        (r / "openssl.cnf").write_text((ZONE_FILES / "openssl-mender-auth.cnf").read_text().replace("@LIBDIR@", str(lib))
                                       .replace("/security-zone", f"{r}/security-zone"))
        (r / "openssl-theia.cnf").write_text((ZONE_FILES / "openssl-theia.cnf").read_text().replace("@LIBDIR@", str(lib)))
        for name, body in (("chown", "true"), ("systemctl", f"echo \"$@\" >> {at}/systemctl.log")):
            (at / name).write_text(f"#!/bin/sh\n{body}\n")
            (at / name).chmod(0o755)
        zenv = {"PATH": f"{img.bin}:{os.environ['PATH']}", "IVX_ZONE_ROOT": str(r), "IVX_ZONE_IDENTITY": str(r / "identity"),
                "IVX_ZONE_OPENSSL_CONF": str(r / "openssl.cnf"), "IVX_ZONE_OPENSSL_THEIA": str(r / "openssl-theia.cnf"),
                "IVX_ZONE_SOFTHSM": str(img.engine), "IVX_ZONE_LIBEXEC": str(img.libexec), "IVX_ZONE_CHOWN": str(at / "chown"),
                "IVX_ZONE_SYSTEMCTL": str(at / "systemctl")}
        z = r / "security-zone"
        said = ""
        for mode in ((), ("theia",)):
            done = subprocess.run(["sh", ZONE_FILES / "ivx-zone", *mode], env=zenv, capture_output=True, text=True, timeout=120)
            said += done.stdout + done.stderr
        gs, gs_py = os.environ.get("IVX_ZONE_GROUND_STATION"), os.environ.get("IVX_ZONE_VAULT_PYTHON")
        print("NOTE the vault's certificates: " + ("ground-station's own code" if gs and gs_py else "OpenSSL in the vault's form"), flush=True)
        ext = at / "vault.ext"

        def issue(csr, name, out, role="rig", ca=(t / "fleet-ca.crt", r / "ca.key")):
            if gs and gs_py and role == "rig":
                subprocess.run([gs_py, HERE.parent / "ivx-zone/vault-issue.py", gs, ca[1], ca[0], csr, name, out], check=True, capture_output=True)
                return
            ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyAgreement\n"
                           f"extendedKeyUsage=clientAuth,serverAuth\nsubjectAltName=URI:theia:{role}:{name},DNS:{name},DNS:{role}.fleet.theia\n")
            subprocess.run(["openssl", "x509", "-req", "-in", csr, "-CA", ca[0], "-CAkey", ca[1], "-days", "1",
                            "-subj", f"/CN={name}/O=perotheia fleet/OU={role}", "-extfile", ext, "-out", out], env=plain, check=True, capture_output=True)

        issue(z / "certs/device.csr", UNIT, at / "station.crt")
        shutil.copy(at / "station.crt", z / "certs/device.crt.laid")
        done = subprocess.run(["sh", ZONE_FILES / "ivx-zone", "theia-cert"], env=zenv, capture_output=True, text=True, timeout=120)
        check("the zone: Theia's key in its token, the vault's certificate laid and kept",
              done.returncode == 0 and (z / "certs/device.uri.pem").exists() and (z / "certs/device.crt").exists(), said + done.stdout + done.stderr)

        # an operator of the fleet (the caller), and one of another fleet
        def caller(name, ca):
            key, csr, crt = at / f"{name}.key", at / f"{name}.csr", at / f"{name}.crt"
            subprocess.run(["openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", key,
                            "-subj", f"/CN={name}", "-out", csr], env=plain, check=True, capture_output=True)
            issue(csr, name, crt, role="operator", ca=ca)
            return crt, key
        op = caller("an-operator", (t / "fleet-ca.crt", r / "ca.key"))
        other = at / "other"
        other.mkdir()
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", other / "ca.key",
                        "-subj", "/CN=another fleet CA", "-days", "1", "-out", other / "ca.crt"], env=plain, check=True, capture_output=True)
        stranger = caller("a-stranger", (other / "ca.crt", other / "ca.key"))

        # the zone's p11-kit server, as its unit runs it (one token, Theia's). It starts a helper for each connection by its
        # path in the image (/usr/libexec/p11-kit/p11-kit-remote), so it runs in the image's root: an unprivileged user
        # namespace, the zone and the socket's folder mounted where a unit has them, SoftHSM's store named as on a unit.
        run = at / "run"
        run.mkdir()
        sock = run / "theia.sock"
        (run / "softhsm2.conf").write_text((z / "tokens/theia/softhsm2.conf").read_text().replace(str(z), "/security-zone"))
        for d in ("security-zone", "run/ivx-zone"):
            (root / d).mkdir(parents=True, exist_ok=True)
        chroot = shutil.which("chroot") or shutil.which("chroot", path="/usr/sbin:/sbin")
        p11 = subprocess.Popen(["unshare", "-rm", "sh", "-c", f"mount --bind {z} {root}/security-zone && mount --bind {run} {root}/run/ivx-zone && "
                                f"exec env -i SOFTHSM2_CONF=/run/ivx-zone/softhsm2.conf {chroot} {root} /usr/libexec/p11-kit/p11-kit-server "
                                f"-f -n /run/ivx-zone/theia.sock --provider /usr/lib/softhsm/libsofthsm2.so pkcs11:token=theia"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for _ in range(100):
            if sock.exists():
                break
            time.sleep(0.1)
        check("the zone's p11-kit server listens", sock.exists())
        cnf = at / "openssl-com.cnf"
        cnf.write_text((ZONE_FILES / "openssl-com.cnf").read_text().replace("@LIBDIR@", str(lib))
                       .replace("/security-zone", str(z)))

        def com_env(drop=()):
            """com's entry as the tree gives it, its paths moved into this test's unit"""
            e = {k: v.replace("/security-zone", str(z)).replace("/etc/ivx/zone/openssl-com.cnf", str(cnf))
                 .replace("/run/ivx-zone/theia.sock", str(sock)) for k, v in env.items() if k.startswith(("THEIA_COM_TLS", "OPENSSL_CONF", "P11_KIT"))}
            e["PATH"] = os.environ["PATH"]
            for k in drop:
                e.pop(k, None)
            return e

        def serve_and_call(e, who):
            log = open(at / "server.log", "w+")
            srv = subprocess.Popen([*grpc_bin, "server", e.get("THEIA_COM_TLS_KEY", ""), e.get("THEIA_COM_TLS_CERT", ""), e.get("THEIA_COM_TLS_CA", "")],
                                   env=e, stdout=subprocess.PIPE, stderr=log, text=True)
            try:
                first = srv.stdout.readline().strip()
                if not first.startswith("LISTENING"):
                    srv.wait(10)
                    log.seek(0)
                    return first + " " + log.read()[-400:]
                port = first.split()[1]
                cl = subprocess.run([*grpc_bin, "client", port, t / "fleet-ca.crt", *who], env={"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"},
                                    capture_output=True, text=True, timeout=30)
                log.seek(0)
                return first + " " + cl.stdout.strip() + ("" if cl.returncode == 0 else " | server: " + log.read()[-300:] + " | client: " + cl.stderr[-300:])
            finally:
                srv.kill()
                srv.wait()
                log.close()

        said = serve_and_call(com_env(), op)
        check("com's mode with com's environment: the zone's key through p11-kit, gRPC serves mutual TLS, a caller of the fleet connects",
              "LISTENING" in said and "READY" in said and "NOT READY" not in said, said)
        said = serve_and_call(com_env(), stranger)
        check("control: a caller of another fleet does not connect", "LISTENING" in said and "NOT READY" in said, said)
        said = serve_and_call(com_env(drop=("OPENSSL_CONF",)), op)
        check("control: without com's OpenSSL configuration the key file is no key: nothing is served", "READY" not in said.replace("NOT READY", ""), said)
        said = serve_and_call(com_env(drop=("P11_KIT_SERVER_ADDRESS",)), op)
        check("control: without the p11-kit server's address the key cannot be used: nothing is served", "READY" not in said.replace("NOT READY", ""), said)
        if os.environ.get("COM"):
            real_com(root, lib, pathlib.Path(os.environ["COM"]).resolve(), grpc_bin, com_env, t / "fleet-ca.crt", op, stranger, at)
        else:
            print("NOTE com itself was not started: COM names no folder", flush=True)
        p11.terminate()
        p11.wait(10)
        sock.unlink(missing_ok=True)
        said = serve_and_call(com_env(), op)
        check("control: with the zone's p11-kit server down: nothing is served", "READY" not in said.replace("NOT READY", ""), said)
        check("no private key in the zone outside its token", not [p for p in z.rglob("*") if p.is_file()
                                                                    and not str(p.relative_to(z)).startswith("tokens/") and b"PRIVATE KEY" in p.read_bytes()])
    print("ALL GOOD" if not bad else f"{bad} WRONG")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
