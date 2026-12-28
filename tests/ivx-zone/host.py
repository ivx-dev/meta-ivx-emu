"""The security zone's first start (ivx-zone), run with the image's own programs against a folder: its layout and modes,
the update client's key made in the engine and judged by Go, Theia's identity key made in a token of its own (3a), and
every refusal that keeps a unit from a new identity.

    python3 host.py RPMS

RPMS is the folder of the built x86-64 packages (tmp/deploy/rpm/corei7_64). As tests/ivx-engine: the image's programs run
out of an unpacked folder (SoftHSM2, pkcs11-provider, p11-kit, OpenSSL, ssh-keygen, Python), no guest and no root. The
script and the OpenSSL config are this layer's own files, as the image installs them, with the folder in front of their
paths. It needs Go, rpm2cpio and cpio. It takes some seconds.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
LAYER = HERE.parent.parent
FILES = LAYER / "recipes-ivx/ivx-zone/files"
sys.path.insert(0, str(HERE.parent / "ivx-engine"))
import host as engine_test   # noqa: E402  the engine test's own way of unpacking the image's programs

MORE = ("openssh-keygen", "libz1", "p11-kit-dev", "openssl-dev")
UNIT = "0b8f6c1e-2a4d-4c3b-9e7f-1a2b3c4d5e6f"     # a made-up device id


class Image(engine_test.Unit):
    """the image's programs, unpacked once; each case gets a unit of its own"""

    def __init__(self, at, rpms):
        super().__init__(at, rpms, None)
        for name in MORE:
            rpm = engine_test.package([rpms], name)
            cpio = subprocess.run(["rpm2cpio", rpm], check=True, capture_output=True).stdout
            subprocess.run(["cpio", "-idmu", "--quiet"], cwd=self.root, input=cpio, check=True)
        lib = self.root / "usr/lib"
        self.bin = at / "bin"
        self.bin.mkdir()
        for program in ("openssl", "ssh-keygen"):
            w = self.bin / program
            w.write_text(f"#!/bin/sh\nexec {lib}/ld-linux-x86-64.so.2 --library-path {lib} {self.root}/usr/bin/{program} \"$@\"\n")
            w.chmod(0o755)
        # the store's initialiser, compiled as the recipe compiles it (against p11-kit's pkcs11.h), run by the image's libc
        self.libexec = at / "libexec"
        self.libexec.mkdir()
        cc = shutil.which("cc") or sys.exit("no C compiler here: nothing was tested")
        subprocess.run([cc, "-O2", "-Wall", "-Werror", "-I", self.root / "usr/include/p11-kit-1", "-I", self.root / "usr/include",
                        "-o", at / "ivx-zone-token", FILES / "ivx-zone-token.c", "-L", self.root / "usr/lib", "-lcrypto", "-ldl",
                        "-Wl,--allow-shlib-undefined"], check=True)
        w = self.libexec / "ivx-zone-token"
        w.write_text(f"#!/bin/sh\nexec {lib}/ld-linux-x86-64.so.2 --library-path {lib} {at}/ivx-zone-token \"$@\"\n")
        w.chmod(0o755)
        # the tests' own look into a token (attributes of a key pair), built the same way
        subprocess.run([cc, "-O2", "-Wall", "-Werror", "-I", self.root / "usr/include/p11-kit-1", "-o", at / "device-attrs.bin",
                        HERE / "device-attrs.c", "-ldl"], check=True)
        self.attrs = at / "device-attrs"
        self.attrs.write_text(f"#!/bin/sh\nexec {lib}/ld-linux-x86-64.so.2 --library-path {lib} {at}/device-attrs.bin \"$@\"\n")
        self.attrs.chmod(0o755)


def tree(z):
    """every file and folder of a zone, its mode and its checksum"""
    out = []
    for p in sorted(z.rglob("*")):
        m = p.lstat().st_mode
        out.append((str(p.relative_to(z)), oct(stat.S_IMODE(m)),
                    hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rpms", type=pathlib.Path)
    a = ap.parse_args()
    go = shutil.which("go") or shutil.which("go", path="/usr/local/go/bin")
    for tool, there in (("go", go), ("rpm2cpio", shutil.which("rpm2cpio")), ("cpio", shutil.which("cpio"))):
        if not there:
            sys.exit(f"{tool} is not here: nothing was tested")
    wrong = 0

    def check(what, good, said=""):
        nonlocal wrong
        wrong += not good
        print(("PASS " if good else "FAIL ") + what + ("" if good else ": " + " ".join(str(said).split())[-400:]), flush=True)
        return good

    with tempfile.TemporaryDirectory() as tmp:
        at = pathlib.Path(tmp)
        img = Image(at, a.rpms.resolve())
        lib = img.root / "usr/lib"
        subprocess.run([go, "build", "-o", at / "taker", HERE.parent / "ivx-engine/taker.go"], check=True, cwd=at,
                       env={**os.environ, "GO111MODULE": "off", "GOTOOLCHAIN": "local", "GOCACHE": str(at / "gocache")})
        n = 0

        def unit(device_id=UNIT, trust=True, private_in_trust=False, answer=None):
            """a unit's root: the image's fleet files, Mender's identity script, the OpenSSL config of the image"""
            nonlocal n
            n += 1
            r = at / f"unit{n}"
            t = r / "usr/share/ivx/trust"
            (t / "release").mkdir(parents=True)
            if trust:
                plain = {"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"}
                subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                                "-keyout", r / "ca.key", "-subj", "/CN=a fleet CA", "-days", "1", "-out", t / "fleet-ca.crt"],
                               env=plain, check=True, capture_output=True)
                for k in ("release", "spare"):
                    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", r / f"{k}.key"],
                                   env=plain, check=True, capture_output=True)
                    subprocess.run(["openssl", "pkey", "-in", r / f"{k}.key", "-pubout", "-out", t / f"release/{k}.pem"],
                                   env=plain, check=True, capture_output=True)
                if private_in_trust:
                    shutil.copy(r / "spare.key", t / "release/spare.pem")
            ident = r / "identity"
            ident.write_text("#!/bin/sh\ncat \"$(dirname \"$0\")/answer\"\n")
            (r / "answer").write_text(f"device_id={device_id}\n" if answer is None else answer)
            ident.chmod(0o755)
            cnf = (FILES / "openssl-mender-auth.cnf").read_text().replace("@LIBDIR@", str(lib)).replace("/security-zone", f"{r}/security-zone")
            (r / "openssl.cnf").write_text(cnf)
            theia_cnf = FILES / "openssl-theia.cnf"
            if theia_cnf.exists():
                (r / "openssl-theia.cnf").write_text(theia_cnf.read_text().replace("@LIBDIR@", str(lib)))
            # com's side, as a test fixture: OpenSSL with the token's PIN from theia's own file (step 2 puts p11-kit's
            # client in front; the key's URI and the PEM do not change)
            (r / "com.cnf").write_text("openssl_conf = c\n[c]\nproviders = p\n[p]\ndefault = d\npkcs11 = k\n[d]\nactivate = 1\n[k]\n"
                                       f"module = {lib}/ossl-modules/pkcs11.so\npkcs11-module-path = {img.engine}\n"
                                       f"pkcs11-module-token-pin = file:{r}/security-zone/principals/theia/pin\nactivate = 1\n")
            return r

        chowns = at / "chown.log"
        (at / "chown").write_text(f"#!/bin/sh\necho \"$*\" >> {chowns}\n")
        (at / "chown").chmod(0o755)

        def start(r, *args, **env):
            e = {"PATH": f"{img.bin}:{os.environ['PATH']}", "IVX_ZONE_ROOT": str(r), "IVX_ZONE_IDENTITY": str(r / "identity"),
                 "IVX_ZONE_OPENSSL_CONF": str(r / "openssl.cnf"), "IVX_ZONE_OPENSSL_THEIA": str(r / "openssl-theia.cnf"),
                 "IVX_ZONE_SOFTHSM": str(img.engine), "IVX_ZONE_LIBEXEC": str(img.libexec), "IVX_ZONE_CHOWN": str(at / "chown"),
                 "IVX_ZONE_SYSTEMCTL": str(at / "systemctl"), **env}
            try:
                done = subprocess.run(["sh", FILES / "ivx-zone", *args], env=e, capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired as x:
                return 124, f"TIMEOUT after 120 s: {x.stdout or ''}{x.stderr or ''}"
            return done.returncode, done.stdout + done.stderr

        def theia_engine(r, *args, conf=None):
            z = r / "security-zone"
            e = {"PATH": f"{img.bin}:{os.environ['PATH']}", "OPENSSL_CONF": str(conf or r / "openssl-theia.cnf"),
                 "SOFTHSM2_CONF": str(z / "tokens/theia/softhsm2.conf")}
            done = subprocess.run(["openssl", *args], env=e, cwd=r, capture_output=True, text=True)
            return done.returncode, done.stdout + done.stderr

        def attrs(r):
            z = r / "security-zone"
            done = subprocess.run([img.attrs, img.engine, "theia", "device", z / "principals/theia/pin"], capture_output=True,
                                  text=True, env={"SOFTHSM2_CONF": str(z / "tokens/theia/softhsm2.conf")})
            return done.stdout + done.stderr

        def engine(r, *args):
            z = r / "security-zone"
            e = {"PATH": f"{img.bin}:{os.environ['PATH']}", "OPENSSL_CONF": str(r / "openssl.cnf"),
                 "SOFTHSM2_CONF": str(z / "tokens/mender-auth/softhsm2.conf")}
            done = subprocess.run(["openssl", *args], env=e, cwd=r, capture_output=True, text=True)
            return done.returncode, done.stdout + done.stderr

        # --- a first start
        r = unit()
        z = r / "security-zone"
        code, said = start(r)
        if not check("a first start makes the zone", code == 0, said):
            print(f"{wrong} WRONG")
            return 1
        modes = {p: m for p, m, _ in tree(z)}
        want = {".": None, "id": "0o755", "certs": "0o755", "trust": "0o755", "trust/release": "0o755", "state": "0o755",
                "tokens": "0o755", "tokens/mender-auth": "0o700", "tokens/mender-auth/store": "0o700",
                "tokens/mender-auth/pin": "0o400", "tokens/mender-auth/softhsm2.conf": "0o600", "tokens/sshd": "0o700",
                "tokens/sshd/ssh_host_ed25519_key": "0o600", "trust/fleet-ca.crt": "0o444", "trust/release/release.pem": "0o444",
                "trust/release/spare.pem": "0o444", "certs/update.pub": "0o644", "certs/ssh_host_ed25519_key.pub": "0o644",
                "id/unit": "0o644", "id/lifecycle": "0o644", "id/kind": "0o644"}
        bad = {p: (modes.get(p), m) for p, m in want.items() if m and modes.get(p) != m}
        check("the layout and every mode are the model's", not bad, bad)
        check("the zone's top folder is 0755", oct(stat.S_IMODE(z.stat().st_mode)) == "0o755")
        loose = [p for p, m, _ in tree(z) if p.startswith("tokens/mender-auth/store/") and int(m, 8) & 0o077]
        check("nothing in the update client's store is readable by a group or others", not loose, loose)
        check("the unit's id is the update client's device id", (z / "id/unit").read_text().strip() == UNIT)
        check("the lifecycle is manufacturing", (z / "id/lifecycle").read_text().strip() == "manufacturing")
        check("the zone says it is emulated, and what that means", (z / "id/kind").read_text().startswith("emulated\n")
              and "root on this unit can use every key" in (z / "id/kind").read_text())
        private = [str(p.relative_to(z)) for p in z.rglob("*") if p.is_file() and not str(p.relative_to(z)).startswith("tokens/")
                   and re.search(rb"PRIVATE KEY", p.read_bytes())]
        check("no private key lies outside tokens/", not private, private)
        pin = (z / "tokens/mender-auth/pin").read_text().strip()
        check("the PIN is not printed", pin not in said and len(pin) == 32, said)
        holders = [str(p) for p in [*z.rglob("*"), *LAYER.joinpath("recipes-ivx/ivx-zone/files").iterdir(),
                                    LAYER / "recipes-mender/mender/files/mender.conf", r / "openssl.cnf"]
                   if p.is_file() and p != z / "tokens/mender-auth/pin" and pin.encode() in p.read_bytes()]
        check("the PIN is in its own file only: no config, unit file or store file holds it", not holders, holders)
        check("the key's URI names the PIN's file, never the PIN", "pin-source=file:/security-zone/tokens/mender-auth/pin" in
              (LAYER / "recipes-mender/mender/files/mender.conf").read_text() and "pin-value" not in
              (LAYER / "recipes-mender/mender/files/mender.conf").read_text())

        # --- the key, judged by Go, and used through the engine as the update client uses it
        ok, why = subprocess.run([at / "taker", z / "certs/update.pub"], capture_output=True, text=True).returncode == 0, ""
        check("the update server takes the unit's public half (Go: the curve by its name)", ok, why)
        conf = json.loads((LAYER / "recipes-mender/mender/files/mender.conf").read_text())
        uri = conf["Security"]["AuthPrivateKey"].replace("/security-zone", f"{r}/security-zone")     # as the update client names it
        (r / "text").write_text("an auth request\n")
        code, said = engine(r, "dgst", "-sha256", "-sign", uri, "-out", "sig", "text")
        plain = {"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"}
        verify = subprocess.run(["openssl", "dgst", "-sha256", "-verify", z / "certs/update.pub", "-signature", r / "sig", r / "text"],
                                env=plain, capture_output=True)
        check("signed through the image's OpenSSL config by mender.conf's own URI; certs/update.pub verifies it",
              code == 0 and verify.returncode == 0, said)
        code, said = engine(r, "req", "-new", "-key", uri, "-subj", f"/CN={UNIT}", "-out", "request")
        check("a certificate request is made with it, and Go takes it",
              code == 0 and subprocess.run([at / "taker", r / "request"], capture_output=True).returncode == 0, said)
        engine(r, "pkey", "-in", uri, "-out", "private")
        check("the private key does not come out", not ((r / "private").exists() and b"PRIVATE" in (r / "private").read_bytes()))
        kg = subprocess.run([img.bin / "ssh-keygen", "-y", "-f", z / "tokens/sshd/ssh_host_ed25519_key"], capture_output=True, text=True)
        check("the host key's public half in certs/ is the key's", kg.returncode == 0 and
              kg.stdout.split()[:2] == (z / "certs/ssh_host_ed25519_key.pub").read_text().split()[:2], kg.stderr)

        # --- Theia's identity key (3a): the zone's second unit makes it in a token of its own, with its request
        code, said = start(r, "theia")
        if not check("theia: the zone's second unit makes Theia's key", code == 0, said):
            print(f"{wrong} WRONG")
            return 1
        waits = "certs/device.csr waits for the station's certificate"
        check("theia: with no certificate it says that the request waits for one", "served to com alone; " + waits in said, said)
        modes = {p: m for p, m, _ in tree(z)}
        want = {"tokens/theia": "0o700", "tokens/theia/store": "0o700", "tokens/theia/softhsm2.conf": "0o600",
                "principals": "0o755", "principals/theia": "0o500", "principals/theia/pin": "0o400",
                "certs/device.pub": "0o644", "certs/device.csr": "0o400", "certs/device.uri.pem": "0o644"}
        bad = {p: (modes.get(p), m) for p, m in want.items() if modes.get(p) != m}
        check("theia: the layout and every mode", not bad, bad)
        loose = [p for p, m, _ in tree(z) if p.startswith("tokens/theia/store/") and int(m, 8) & 0o077]
        check("theia: nothing in its store is readable by a group or others", not loose, loose)
        log = chowns.read_text() if chowns.exists() else ""
        check("theia: the store goes to the zone's user (p11-kit server's), the PIN file and its folder to theia",
              f"-R ivx-zone:ivx-zone {z}/tokens/theia" in log and f"theia:theia {z}/principals/theia/pin" in log
              and f"theia:theia {z}/principals/theia" in log.splitlines(), log)
        conf = (z / "tokens/theia/softhsm2.conf").read_text() if (z / "tokens/theia/softhsm2.conf").exists() else ""
        check("theia: its SoftHSM2 config names its own store, and SoftHSM's hashed ECDSA is off (as for the update key)",
              f"directories.tokendir = {z}/tokens/theia/store" in conf and "slots.mechanisms = -CKM_ECDSA_SHA1," in conf and "CKM_ECDSA_SHA256" in conf, conf)
        a = attrs(r)
        ids = re.findall(r"id=([0-9a-f]*)", a)
        check("theia: one private key 'device': private, sensitive, never extractable, made in the token, for signing",
              "private n=1 private=1 sensitive=1 extractable=0 never_extractable=1 local=1 sign=1" in a, a)
        check("theia: one public half, with the private key's CKA_ID (pkcs11-provider pairs them by it)",
              "public n=1" in a and len(ids) == 2 and ids[0] and ids[0] == ids[1], a)
        check("theia: logged in with the PIN, the key's value is still refused", "value refused" in a, a)
        tpin = (z / "principals/theia/pin").read_text().strip() if (z / "principals/theia/pin").exists() else ""
        check("theia: its PIN is 32 characters and not printed", len(tpin) == 32 and tpin not in said, said)
        holders = [str(p) for p in [*z.rglob("*"), *FILES.iterdir(), r / "openssl-theia.cnf"]
                   if p.is_file() and p != z / "principals/theia/pin" and tpin and tpin.encode() in p.read_bytes()]
        check("theia: the PIN is in its own file only", not holders, holders)
        check("theia: the PIN is not the update client's", tpin != pin)
        check("theia: a key made here says so: certs/device.origin is 'zone'",
              (z / "certs/device.origin").exists() and (z / "certs/device.origin").read_text() == "zone\n")
        code, said = theia_engine(r, "pkey", "-in", f"pkcs11:token=theia;object=device;type=public", "-pubin", "-pubout")
        dpub = (z / "certs/device.pub").read_text() if (z / "certs/device.pub").exists() else ""
        check("theia: certs/device.pub is the token's public half", code == 0 and said.strip() == dpub.strip() and dpub, said)
        check("theia: the update server's Go takes it (the curve by its name)",
              subprocess.run([at / "taker", z / "certs/device.pub"], capture_output=True).returncode == 0)
        req = subprocess.run(["openssl", "req", "-in", z / "certs/device.csr", "-noout", "-verify", "-subject", "-pubkey"],
                             env=plain, capture_output=True, text=True)
        check("theia: certs/device.csr is signed by the key, for CN = id/unit, with device.pub in it",
              req.returncode == 0 and f"CN={UNIT}" in req.stdout.replace(" = ", "=") and dpub and dpub.strip() in req.stdout,
              req.stdout + req.stderr)
        check("theia: Go takes the request", subprocess.run([at / "taker", z / "certs/device.csr"], capture_output=True).returncode == 0)
        pem = (z / "certs/device.uri.pem").read_text() if (z / "certs/device.uri.pem").exists() else ""
        der = subprocess.run(["openssl", "asn1parse", "-in", z / "certs/device.uri.pem"], env=plain, capture_output=True, text=True)
        check("theia: certs/device.uri.pem is pkcs11-provider's URI form, naming the token and the key, and no PIN",
              pem.startswith("-----BEGIN PKCS#11 PROVIDER URI-----") and "PRIVATE KEY" not in pem and "token=theia" in der.stdout
              and "object=device" in der.stdout and "pin" not in der.stdout.lower(), pem + der.stdout + der.stderr)

        # com's TLS with that PEM as its key file: the fleet's CA signs the request, s_server serves, s_client checks
        subprocess.run(["openssl", "x509", "-req", "-in", z / "certs/device.csr", "-CA", z / "trust/fleet-ca.crt", "-CAkey",
                        r / "ca.key", "-days", "1", "-out", r / "device.crt"], env=plain, capture_output=True)

        def serve(conf, cert=None, zone=None):
            zz = zone or z           # the unit whose key, PIN store and fleet CA are used
            with socket.socket() as so:
                so.bind(("127.0.0.1", 0))
                port = so.getsockname()[1]
            e = {"PATH": f"{img.bin}:{os.environ['PATH']}", "OPENSSL_CONF": str(conf),
                 "SOFTHSM2_CONF": str(zz / "tokens/theia/softhsm2.conf")}
            srv = subprocess.Popen(["openssl", "s_server", "-accept", f"127.0.0.1:{port}", "-naccept", "1", "-www", "-cert", cert or r / "device.crt",
                                    "-key", zz / "certs/device.uri.pem"], env=e, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
            try:
                first = ""
                while "ACCEPT" not in first:        # it may say something first; it ends when it has no key
                    line = srv.stdout.readline()
                    if not line:
                        srv.wait(10)
                        return first
                    first += line
                cl = subprocess.run(["openssl", "s_client", "-connect", f"127.0.0.1:{port}", "-CAfile", zz / "trust/fleet-ca.crt",
                                     "-verify_return_error"], env=plain, input="", capture_output=True, text=True, timeout=30)
                try:
                    srv.wait(10)    # a failed handshake is no accept: then it waits on, and is ended below
                except subprocess.TimeoutExpired:
                    pass
                return cl.stdout + cl.stderr + "\nSERVER: " + first
            finally:
                srv.kill()
                srv.wait()
        said = serve(r / "com.cnf")
        check("theia: com's TLS with certs/device.uri.pem as its key (the PIN from theia's file): TLSv1.3, the fleet's CA verifies",
              "Verify return code: 0 (ok)" in said and "TLSv1.3" in said, [l for l in said.split("SERVER:")[-1].splitlines() if "error" in l.lower() or "ACCEPT" in l][:4])
        said = serve("/dev/null")
        check("theia: control: without pkcs11-provider the same PEM gives no key, and nothing is served",
              "Verify return code: 0 (ok)" not in said and "ACCEPT" not in said, said[-300:])

        # --- every later start: nothing anew
        def kept(z):     # SoftHSM rewrites its token.object (its own bookkeeping) at every login; the keys stay
            return [x for x in tree(z) if not x[0].endswith("/token.object")]
        before = kept(z)
        code, said = start(r)
        code2, said2 = start(r, "theia")
        after = kept(z)
        check("a second start of both units changes nothing (but SoftHSM's own token.object): the keys and their public halves stay",
              code == 0 and code2 == 0 and after == before,
              [said2] + [x for x in after if x not in before] + ["was:"] + [x for x in before if x not in after])

        # --- no silent new identity
        def refused(what, r, mend, needle):
            z = r / "security-zone"
            pub = (z / "certs/update.pub").read_bytes() if (z / "certs/update.pub").exists() else b""
            mend(z)
            code, said = start(r)
            check(f"refused, and says why: {what}", code != 0 and "REFUSED" in said and needle in said, said)
            check(f"... and makes nothing anew: {what}",
                  (z / "certs/update.pub").read_bytes() == pub if pub else True)
            return said

        def empty_store(z):
            for p in (z / "tokens/mender-auth/store").iterdir():
                shutil.rmtree(p)

        for what, mend, needle in (
                ("the update client's store is gone", lambda z: shutil.rmtree(z / "tokens/mender-auth/store"), "store is gone"),
                ("its key is gone from the engine", empty_store, "no more"),
                ("the host key is gone", lambda z: (z / "tokens/sshd/ssh_host_ed25519_key").unlink(), "host key"),
                ("the zone is another unit's", lambda z: (z / "id/unit").write_text("another\n"), "is of the unit")):
            u = unit()
            start(u)
            said = refused(what, u, mend, needle)
            if what.startswith("the update client's store"):
                check("... and no store was made again", not (u / "security-zone/tokens/mender-auth/store").exists())
        # the control: a unit that never had a key gets one (the same refusal would be wrong there)
        u = unit()
        code, said = start(u)
        check("control: a unit that never had a key gets one", code == 0 and (u / "security-zone/certs/update.pub").exists(), said)

        # --- a key that exists is never destroyed: only its public half was lost
        uz = u / "security-zone"
        keep = kept(uz)
        for half in ("certs/update.pub", "certs/ssh_host_ed25519_key.pub"):
            (uz / half).unlink()
        code, said = start(u)
        check("the public halves alone lost: written again from the keys, the same as before, and no key made",
              code == 0 and kept(uz) == keep and "written again" in said and "made" not in said, said)
        # cut off before the key was made (a store without a key, no public half): nobody can have announced it
        (uz / "certs/update.pub").unlink()
        empty_store(uz)
        code, said = start(u)
        check("cut off before the key was made: made anew, and taken by Go", code == 0 and "key is made" in said and
              subprocess.run([at / "taker", uz / "certs/update.pub"], capture_output=True).returncode == 0, said)
        was = kept(uz)
        tok = subprocess.run([img.libexec / "ivx-zone-token", img.engine, "mender-auth", uz / "tokens/mender-auth/pin"],
                             env={"SOFTHSM2_CONF": str(uz / "tokens/mender-auth/softhsm2.conf")}, capture_output=True, text=True)
        check("the store's initialiser refuses a store that has a token: it is never initialised again",
              tok.returncode != 0 and "has a token already" in tok.stderr and kept(uz) == was, tok.stderr)

        # --- Theia's key: no silent new identity either, and Theia's trouble never holds the update client or the shell
        def theia_refused(what, mend, needle):
            u = unit()
            start(u)
            start(u, "theia")
            uz = u / "security-zone"
            try:
                mend(uz)
            except OSError as e:
                check(f"theia: a made key to take away: {what}", False, e)
                return
            pub = (uz / "certs/device.pub").read_bytes() if (uz / "certs/device.pub").exists() else b""
            code, said = start(u, "theia")
            check(f"theia: refused, and says why: {what}", code != 0 and "REFUSED" in said and needle in said, said)
            check(f"theia: ... and makes nothing anew: {what}",
                  not pub or not (uz / "certs/device.pub").exists() or (uz / "certs/device.pub").read_bytes() == pub)
            code, said = start(u)
            check(f"theia: ... and the zone's first unit (update client, shell server) still starts: {what}", code == 0, said)

        def empty_theia(z):
            for p in (z / "tokens/theia/store").iterdir():
                shutil.rmtree(p)

        def other_pub(z):
            (z / "certs/device.pub").write_text((z / "certs/update.pub").read_text())

        def no_pin(z):
            (z / "principals/theia").chmod(0o700)
            (z / "principals/theia/pin").unlink()
        for what, mend, needle in (
                ("Theia's store is gone", lambda z: shutil.rmtree(z / "tokens/theia/store"), "store is gone"),
                ("Theia's key is gone from the engine", empty_theia, "no more"),
                ("Theia's PIN is gone", no_pin, "store is gone"),
                ("certs/device.pub is not the token's", other_pub, "not the one")):
            theia_refused(what, mend, needle)
        u = unit()
        code, said = start(u, "theia")
        check("theia: refused before the zone is made (its first unit runs first)", code != 0 and "REFUSED" in said
              and "zone" in said and not (u / "security-zone/tokens/theia").exists(), said)
        start(u)
        uz = u / "security-zone"
        code, said = start(u, "theia")
        check("theia: control: a unit whose zone is made, and that never had Theia's key, gets one", code == 0, said)
        keep = kept(uz)
        dpub = (uz / "certs/device.pub").read_text() if (uz / "certs/device.pub").exists() else "none"
        dpem = (uz / "certs/device.uri.pem").read_text() if (uz / "certs/device.uri.pem").exists() else "none"
        for half in ("certs/device.pub", "certs/device.csr", "certs/device.uri.pem"):
            (uz / half).unlink(missing_ok=True)
        code, said = start(u, "theia")
        req = subprocess.run(["openssl", "req", "-in", uz / "certs/device.csr", "-noout", "-verify", "-pubkey"], env=plain,
                             capture_output=True, text=True)
        check("theia: the public files alone lost: written again from the key (the same key, a new request), no key made",
              code == 0 and "written again" in said and "made" not in said and (uz / "certs/device.pub").read_text() == dpub
              and (uz / "certs/device.uri.pem").read_text() == dpem and dpub.strip() in req.stdout
              and [x for x in kept(uz) if not x[0].startswith("certs/device.csr")] ==
              [x for x in keep if not x[0].startswith("certs/device.csr")], said)
        for half in ("certs/device.pub", "certs/device.csr", "certs/device.uri.pem"):     # a cut before the key: no request yet
            (uz / half).unlink(missing_ok=True)
        if (uz / "tokens/theia/store").exists():
            empty_theia(uz)
        code, said = start(u, "theia")
        check("theia: cut off before the key was made: made anew", code == 0 and "key is made" in said and
              "public n=1" in attrs(u), said)

        # --- a key that a certificate may have been asked for is never made anew, though its public half and PIN be lost
        def lost_half_and_pin(keep_csr, crt):
            u = unit()
            start(u)
            start(u, "theia")
            uz = u / "security-zone"
            if crt:
                subprocess.run(["openssl", "x509", "-req", "-in", uz / "certs/device.csr", "-CA", uz / "trust/fleet-ca.crt", "-CAkey",
                                u / "ca.key", "-days", "1", "-out", uz / "certs/device.crt"], env=plain, check=True, capture_output=True)
            if not keep_csr:
                (uz / "certs/device.csr").unlink()
            (uz / "certs/device.pub").unlink()
            (uz / "principals/theia").chmod(0o700)
            (uz / "principals/theia/pin").unlink()
            return u, uz, kept(uz)
        for what, keep_csr, crt in (("certs/device.crt is laid", False, True), ("certs/device.csr is there", True, False),
                                    ("both are there", True, True)):
            u, uz, before = lost_half_and_pin(keep_csr, crt)
            code, said = start(u, "theia")
            check(f"theia: public half and PIN lost, and {what}: refused, says why, the store untouched",
                  code != 0 and "REFUSED" in said and "certificate" in said and kept(uz) == before, said)
        u, uz, before = lost_half_and_pin(False, False)
        code, said = start(u, "theia")
        check("theia: control: public half and PIN lost, neither request nor certificate: made anew",
              code == 0 and "key is made" in said and "public n=1" in attrs(u), said)

        # --- a provider that ever wrote the private key out: its "URI form" is refused and not laid
        fake = at / "exporting"
        fake.mkdir(exist_ok=True)
        (fake / "openssl").write_text(f"""#!/bin/sh
for a in "$@"; do case $a in *device.uri.pem.new) printf '%s\\n' '-----BEGIN PKCS#11 PROVIDER URI-----' 'AAAA' \
    '-----END PKCS#11 PROVIDER URI-----' '-----BEGIN PRIVATE KEY-----' 'AAAA' '-----END PRIVATE KEY-----' > "$a"; exit 0;; esac; done
exec {img.bin}/openssl "$@"
""")
        (fake / "openssl").chmod(0o755)
        u = unit()
        start(u)
        code, said = start(u, "theia", PATH=f"{fake}:{img.bin}:{os.environ['PATH']}")
        uz = u / "security-zone"
        check("theia: a URI form with a private key in it is refused, and none is laid",
              code != 0 and "REFUSED" in said and "PRIVATE KEY" in said and not (uz / "certs/device.uri.pem").exists()
              and not (uz / "certs/device.uri.pem.new").exists(), said)

        # --- the named far path (P6): a key made off the unit, laid once by ivx-unit for the zone, imported into its token
        other_ca = at / "other-ca"
        other_ca.mkdir()
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout",
                        other_ca / "ca.key", "-subj", "/CN=another fleet", "-days", "1", "-out", other_ca / "ca.crt"],
                       env=plain, check=True, capture_output=True)

        # A unit's certificate as the fleet's vault issues it: its own code (vault-issue.py) when a checkout of ground-station
        # and a Python with `cryptography` are named; else OpenSSL with the same subject and names (said so below).
        gs, gs_py = os.environ.get("IVX_ZONE_GROUND_STATION"), os.environ.get("IVX_ZONE_VAULT_PYTHON")
        print("NOTE the vault's certificates: " + ("ground-station's own code" if gs and gs_py else
              "OpenSSL in the vault's form (IVX_ZONE_GROUND_STATION and IVX_ZONE_VAULT_PYTHON name the vault's code)"), flush=True)
        vault_ext = at / "vault.ext"

        def forged(csr, out, ca_crt, ca_key, subj, san):
            """OpenSSL's certificate with the subject and names given (the vault's form, or one it never writes)"""
            vault_ext.write_text(f"basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyAgreement\n"
                                 f"extendedKeyUsage=clientAuth,serverAuth\nsubjectAltName={san}\n")
            subprocess.run(["openssl", "x509", "-req", "-in", csr, "-CA", ca_crt, "-CAkey", ca_key, "-days", "1", "-subj", subj,
                            "-extfile", vault_ext, "-out", out], env=plain, check=True, capture_output=True)

        def vault(csr, name, out, ca_crt, ca_key):
            if gs and gs_py:
                subprocess.run([gs_py, HERE / "vault-issue.py", gs, ca_key, ca_crt, csr, name, out], check=True, capture_output=True)
            else:
                forged(csr, out, ca_crt, ca_key, f"/CN={name}/O=perotheia fleet/OU=rig", f"URI:theia:rig:{name},DNS:{name},DNS:rig.fleet.theia")

        def far_unit(kind="ec", ca=True, cn=UNIT, cert_of_other_key=False):
            u = unit()
            imp = u / "security-zone/import"
            imp.mkdir(parents=True)
            imp.chmod(0o700)
            algo = (["-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256"] if kind == "ec"
                    else ["-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072"])         # the vault signs RSA of 3072 bits and more
            subprocess.run(["openssl", "genpkey", *algo, "-out", imp / "theia.key"], env=plain, check=True, capture_output=True)
            k = imp / "theia.key"
            if cert_of_other_key:
                k = u / "another.key"
                subprocess.run(["openssl", "genpkey", *algo, "-out", k], env=plain, check=True, capture_output=True)
            subprocess.run(["openssl", "req", "-new", "-key", k, "-subj", f"/CN={cn}", "-out", u / "far.csr"],
                           env=plain, check=True, capture_output=True)
            ca_crt, ca_key = (u / "usr/share/ivx/trust/fleet-ca.crt", u / "ca.key") if ca else (other_ca / "ca.crt", other_ca / "ca.key")
            vault(u / "far.csr", cn, imp / "theia.crt", ca_crt, ca_key)
            (imp / "theia.key").chmod(0o400)
            shutil.copy(imp / "theia.key", u / "pack-theia.key")
            shutil.copy(imp / "theia.crt", u / "pack-theia.crt")
            return u

        def pub_of(key):
            return subprocess.run(["openssl", "pkey", "-in", key, "-pubout"], env=plain, capture_output=True, text=True).stdout

        u = far_unit()
        uz = u / "security-zone"
        start(u)
        code, said = start(u, "theia")
        check("far: the pack's key is taken into Theia's token, and says so", code == 0 and "from the pack" in said, said)
        a = attrs(u)
        ids = re.findall(r"id=([0-9a-f]*)", a)
        check("far: in the token as a key that came from outside: private, sensitive, not extractable, not made there",
              "private n=1 private=1 sensitive=1 extractable=0 never_extractable=0 local=0 sign=1" in a, a)
        check("far: one public half, with the private key's CKA_ID", "public n=1" in a and len(ids) == 2 and ids[0] and ids[0] == ids[1], a)
        check("far: logged in, its value is refused", "value refused" in a, a)
        check("far: certs/device.pub is the pack's key's public half",
              (uz / "certs/device.pub").exists() and (uz / "certs/device.pub").read_text().strip() == pub_of(u / "pack-theia.key").strip())
        check("far: certs/device.crt is the pack's certificate, and certs/device.origin says 'pack'",
              (uz / "certs/device.crt").exists() and (uz / "certs/device.crt").read_bytes() == (u / "pack-theia.crt").read_bytes()
              and (uz / "certs/device.origin").exists() and (uz / "certs/device.origin").read_text() == "pack\n")
        left = [str(p.relative_to(uz)) for p in uz.rglob("*") if p.is_file() and not str(p.relative_to(uz)).startswith("tokens/")
                and b"PRIVATE KEY" in p.read_bytes()]
        check("far: the pack's copy is gone (import/ wiped), no private key outside tokens/", not (uz / "import").exists() and not left,
              (left, sorted(str(p) for p in (uz / "import").glob("*")) if (uz / "import").exists() else []))
        said = serve(u / "com.cnf", uz / "certs/device.crt", uz)
        check("far: com's TLS with the imported key and the pack's certificate: TLSv1.3, verify 0",
              "Verify return code: 0 (ok)" in said and "TLSv1.3" in said, said.split("SERVER:")[0][-300:])
        keep = kept(uz)
        code, said = start(u, "theia")
        check("far: a second start changes nothing", code == 0 and kept(uz) == keep, said)
        (uz / "import").mkdir()
        shutil.copy(u / "pack-theia.key", uz / "import/theia.key")
        shutil.copy(u / "pack-theia.crt", uz / "import/theia.crt")
        code, said = start(u, "theia")
        check("far: the same pack laid again (a card written anew): its copy is wiped, nothing else changes",
              code == 0 and "wiped" in said and not (uz / "import").exists() and kept(uz) == keep, said)
        (uz / "import").mkdir()
        subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", uz / "import/theia.key"],
                       env=plain, check=True, capture_output=True)
        shutil.copy(u / "pack-theia.crt", uz / "import/theia.crt")
        code, said = start(u, "theia")
        check("far: a pack with another key, for a unit that has its key: refused, the token unchanged, the key left for a person",
              code != 0 and "REFUSED" in said and "another" in said and (uz / "import/theia.key").exists()
              and [x for x in kept(uz) if x[0] != "import" and not x[0].startswith("import/")] == keep,
              (said, sorted(set(x[0] for x in kept(uz)) ^ set(x[0] for x in keep)),
               [a[0] for a, b in zip([x for x in kept(uz) if x[0] != "import" and not x[0].startswith("import/")], keep) if a != b]))
        for what, kw, needle in (("the certificate is of another key", {"cert_of_other_key": True}, "not the certificate's"),
                                 ("the certificate is of another fleet", {"ca": False}, "fleet"),
                                 ("the certificate is of another unit", {"cn": "another-unit"}, "not of this unit"),
                                 ("the key is RSA", {"kind": "rsa"}, "P-256")):
            u = far_unit(**kw)
            start(u)
            code, said = start(u, "theia")
            check(f"far: refused, and says why: {what}; no key made", code != 0 and "REFUSED" in said and needle in said
                  and not (u / "security-zone/certs/device.pub").exists() and not (u / "security-zone/tokens/theia").exists(), said)
            code, said = start(u)
            check(f"far: ... and the zone's first unit still starts: {what}", code == 0, said)

        # --- the enrolment code (default pack): signed into the request, which only root reads; gone once the certificate is good
        (at / "systemctl").write_text(f"#!/bin/sh\necho \"$@\" >> {at}/systemctl.log\n")
        (at / "systemctl").chmod(0o755)
        enrol = "0123456789abcdef0123456789abcdef"

        def code_unit(code=enrol):
            u = unit()
            imp = u / "security-zone/import"
            imp.mkdir(parents=True)
            imp.chmod(0o700)
            (imp / "enrol-code").write_text(code + "\n")
            (imp / "enrol-code").chmod(0o400)
            start(u)
            return u, u / "security-zone"

        def req_text(uz):
            return subprocess.run(["openssl", "req", "-in", uz / "certs/device.csr", "-noout", "-text", "-verify", "-subject", "-nameopt", "RFC2253"],
                                  env=plain, capture_output=True, text=True)

        def sign(uz, u, csr=None, ca=None):
            ca_crt, ca_key = ca or (uz / "trust/fleet-ca.crt", u / "ca.key")
            out = u / "station.crt"
            vault(csr or uz / "certs/device.csr", UNIT, out, ca_crt, ca_key)
            shutil.copy(out, uz / "certs/device.crt.laid")

        def lay_forged(uz, u, subj, san):
            forged(uz / "certs/device.csr", u / "station.crt", uz / "trust/fleet-ca.crt", u / "ca.key", subj, san)
            shutil.copy(u / "station.crt", uz / "certs/device.crt.laid")

        def started():
            log = at / "systemctl.log"
            said = log.read_text() if log.exists() else ""
            log.unlink(missing_ok=True)
            return said

        u, uz = code_unit()
        code, said = start(u, "theia")
        q = req_text(uz)
        pw = re.findall(r"challengePassword\s*:(.*)", q.stdout)
        check("enrolment: the request carries the code as its one challengePassword, signed with it", code == 0 and pw == [enrol]
              and ("verify OK" in q.stdout + q.stderr or "Certificate request self-signature verify OK" in q.stdout + q.stderr), (said, q.stdout[-600:], q.stderr))
        check("enrolment: the request's subject is CN = the device id, and nothing beside it", f"subject=CN={UNIT}\n" in q.stdout, q.stdout[:300])
        check("enrolment: the request is root's alone (0400), the code stays root's in import/ (0400 in 0700)",
              stat.S_IMODE((uz / "certs/device.csr").stat().st_mode) == 0o400
              and stat.S_IMODE((uz / "import/enrol-code").stat().st_mode) == 0o400 and stat.S_IMODE((uz / "import").stat().st_mode) == 0o700)
        holders = sorted(str(p.relative_to(uz)) for p in uz.rglob("*") if p.is_file() and enrol.encode() in p.read_bytes())
        check("enrolment: the code is in no other file of the zone (the request has it in its DER), and not said", holders == ["import/enrol-code"]
              and enrol not in said, (holders, said))
        keep = kept(uz)
        code, said = start(u, "theia")
        check("enrolment: a second start before the certificate changes nothing", code == 0 and kept(uz) == keep and not started(), said)
        names = f"URI:theia:rig:{UNIT},DNS:{UNIT},DNS:rig.fleet.theia"
        for what, how in (("of another key", "key"), ("of another fleet", "ca"),
                          ("of another unit, in the vault's form", "cn"), ("in the old form, CN alone", "old"),
                          ("with an attribute more in its subject", "more"), ("with a second CN", "twocn"),
                          ("with a name more than the vault writes", "san"), ("without the vault's names", "nosan")):
            other = u / f"other-{how}"
            other.mkdir()
            if how == "key":
                subprocess.run(["openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", other / "k",
                                "-subj", f"/CN={UNIT}", "-out", other / "csr"], env=plain, check=True, capture_output=True)
                sign(uz, u, other / "csr")
            elif how == "ca":
                sign(uz, u, ca=(other_ca / "ca.crt", other_ca / "ca.key"))
            elif how == "cn":
                lay_forged(uz, u, "/CN=another-unit/O=perotheia fleet/OU=rig", "URI:theia:rig:another-unit,DNS:another-unit,DNS:rig.fleet.theia")
            elif how == "old":
                lay_forged(uz, u, f"/CN={UNIT}", names)
            elif how == "more":
                lay_forged(uz, u, f"/CN={UNIT}/O=perotheia fleet/OU=rig/L=somewhere", names)
            elif how == "twocn":
                lay_forged(uz, u, f"/CN={UNIT}/CN=another-unit/O=perotheia fleet/OU=rig", names)
            elif how == "san":
                lay_forged(uz, u, f"/CN={UNIT}/O=perotheia fleet/OU=rig", names + ",DNS:elsewhere.example")
            else:
                lay_forged(uz, u, f"/CN={UNIT}/O=perotheia fleet/OU=rig", "DNS:rig.fleet.theia")
            code, said = start(u, "theia-cert")
            check(f"enrolment: a certificate {what} is refused and set aside; the code and the request stay; Theia is not started",
                  code != 0 and "REFUSED" in said and not (uz / "certs/device.crt").exists() and not (uz / "certs/device.crt.laid").exists() and (uz / "certs/device.crt.refused").exists()
                  and (uz / "import/enrol-code").exists() and (uz / "certs/device.csr").exists() and not started(), said)
        sign(uz, u)
        crt = (uz / "certs/device.crt.laid").read_bytes()
        code, said = start(u, "theia-cert")
        check("enrolment: the station's good certificate: the code and the request are gone, the certificate 0644, Theia started",
              code == 0 and not (uz / "import").exists() and not (uz / "certs/device.csr").exists()
              and (uz / "certs/device.crt").read_bytes() == crt and stat.S_IMODE((uz / "certs/device.crt").stat().st_mode) == 0o644
              and "start --no-block theia-supervisor.service" in started(), said)
        holders = [str(p.relative_to(uz)) for p in uz.rglob("*") if p.is_file() and enrol.encode() in p.read_bytes()]
        check("enrolment: then the code is in no file of the zone", not holders, holders)
        keep = kept(uz)
        code, said = start(u, "theia")
        check("enrolment: the next start makes no new request and changes nothing", code == 0 and kept(uz) == keep
              and not (uz / "certs/device.csr").exists(), said)
        said = serve(u / "com.cnf", uz / "certs/device.crt", uz)
        check("enrolment: com's TLS with the zone's key and the station's certificate: TLSv1.3, verify 0",
              "Verify return code: 0 (ok)" in said and "TLSv1.3" in said, said.split("SERVER:")[0][-300:])

        u, uz = code_unit()
        start(u, "theia")
        sign(uz, u)
        code, said = start(u, "theia")
        check("enrolment: cut after the certificate was laid, before it was looked at: the next start does the same, without starting Theia itself",
              code == 0 and not (uz / "import").exists() and not (uz / "certs/device.csr").exists() and (uz / "certs/device.crt").exists()
              and not started(), said)
        # A board without a battery starts with an old clock: here it is the certificate's first day that is after now.
        (at / "clock").write_text(f"#!/bin/sh\necho \"$@\" >> {at}/clock.log\n")
        (at / "clock").chmod(0o755)
        clock = {"IVX_ZONE_SET_CLOCK": str(at / "clock")}

        def moved():
            log = at / "clock.log"
            said = log.read_text() if log.exists() else ""
            log.unlink(missing_ok=True)
            return said

        def later(uz, u, to, ca=None):
            """a certificate in the vault's form whose first day is 1 January 2090"""
            ca_crt, ca_key = ca or (uz / "trust/fleet-ca.crt", u / "ca.key")
            ext, db = u / "later.ext", u / "later"
            shutil.rmtree(db, ignore_errors=True)
            db.mkdir()
            (db / "index").write_text("")
            (db / "serial").write_text("7001\n")
            ext.write_text(f"[ca]\ndefault_ca=c\n[c]\ndatabase={db}/index\nserial={db}/serial\nnew_certs_dir={db}\ndefault_md=sha256\npolicy=p\nx509_extensions=e\n"
                           "[p]\ncommonName=supplied\norganizationName=optional\norganizationalUnitName=optional\n"
                           f"[e]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyAgreement\nextendedKeyUsage=clientAuth,serverAuth\nsubjectAltName={names}\n")
            subprocess.run(["openssl", "ca", "-batch", "-notext", "-preserveDN", "-config", ext, "-in", uz / "certs/device.csr", "-cert", ca_crt, "-keyfile", ca_key, "-subj", f"/CN={UNIT}/O=perotheia fleet/OU=rig",
                            "-startdate", "20900101000000Z", "-enddate", "99991231235959Z", "-out", u / "later.crt"], env=plain, check=True, capture_output=True)
            shutil.copy(u / "later.crt", uz / to)

        for what, to in (("laid by a station", "certs/device.crt.laid"), ("there since a start before", "certs/device.crt")):
            u, uz = code_unit()
            start(u, "theia")
            later(uz, u, to)
            started()
            code, said = start(u, "theia-cert", **clock)
            check(f"clock: a good certificate {what}, its first day after now: kept, Theia started, the clock moved forward to that day, and it says so",
                  code == 0 and (uz / "certs/device.crt").read_bytes() == (u / "later.crt").read_bytes() and not (uz / "certs/device.crt.refused").exists()
                  and moved() == "@3786912000\n" and "moved forward" in said and "start --no-block theia-supervisor.service" in started(), said)
        code, said = start(u, "theia-look", **clock)
        check("look: an update asks whether the certificate is good: yes, and nothing is changed", code == 0 and not moved() and not started()
              and (uz / "certs/device.crt").exists(), said)
        code, said = start(u, "theia", **clock)
        check("theia: with its certificate it says that the key is there, and not that anything waits",
              code == 0 and (uz / "certs/device.crt").exists() and "served to com alone" in said and "waits" not in said, said)
        moved(), started()
        for what, how in (("of another fleet", {"ca": (other_ca / "ca.crt", other_ca / "ca.key")}), ("of another key", {})):
            u, uz = code_unit()
            start(u, "theia")
            later(uz, u, "certs/device.crt", **how)
            if not how:
                (uz / "certs/device.pub").write_text("another\n")
            code, said = start(u, "theia-look", **clock)
            check(f"look: one {what}: no, and it stays where it is", code != 0 and (uz / "certs/device.crt").exists() and not moved(), said)
            started()
            code, said = start(u, "theia-cert", **clock)
            check(f"clock: one {what}, its first day after now: set aside, the clock is not touched, Theia not started",
                  code != 0 and not (uz / "certs/device.crt").exists() and (uz / "certs/device.crt.refused").exists() and not moved() and not started(), said)
        u, uz = code_unit()
        start(u, "theia")
        sign(uz, u)
        start(u, "theia-cert", **clock)
        check("clock: a good certificate whose first day is past: the clock is not touched", not moved())
        good = (uz / "certs/device.crt").read_bytes()
        (uz / "certs/device.crt.laid").write_text("no certificate\n")
        code, said = start(u, "theia-cert", **clock)
        check("enrolment: a bad one laid beside a good one: the bad one is set aside, the good one stays", code != 0 and "REFUSED" in said
              and (uz / "certs/device.crt").read_bytes() == good and (uz / "certs/device.crt.refused").read_text() == "no certificate\n"
              and not (uz / "certs/device.crt.laid").exists(), said)
        u, uz = code_unit()
        start(u, "theia")
        later(uz, u, "certs/device.crt")
        for what, text, moves in (("a good one whose first day is after now: the clock is moved to the good one's day", None, True),
                                  ("one that is not good either: the clock is not touched", "no certificate\n", False)):
            if text:
                (uz / "certs/device.crt").write_text(text)
            (uz / "certs/device.crt.laid").write_text("no certificate\n")
            there = (uz / "certs/device.crt").read_bytes()
            code, said = start(u, "theia-cert", **clock)
            check(f"clock: a bad one laid beside {what}", code != 0 and "REFUSED" in said and moved() == ("@3786912000\n" if moves else "")
                  and (uz / "certs/device.crt").read_bytes() == there and not (uz / "certs/device.crt.laid").exists(), said)
        started()
        # the certificate that theia made with the vault's own code (vault-fixture/README): the check takes it as it is
        u = unit()
        start(u)
        uz = u / "security-zone"
        fx = HERE / "vault-fixture"
        for f, to in (("device.pub", "certs/device.pub"), ("device.crt", "certs/device.crt"), ("fleet-ca.crt", "trust/fleet-ca.crt")):
            (uz / to).unlink(missing_ok=True)
            shutil.copy(fx / f, uz / to)
        code, said = start(u, "theia-cert")
        check("enrolment: the vault's own certificate (vault-fixture) is kept, and Theia started", code == 0 and (uz / "certs/device.crt").exists()
              and "start --no-block theia-supervisor.service" in started(), said)

        u, uz = code_unit("0123456789ABCDEF0123456789ABCDEF")
        code, said = start(u, "theia")
        check("enrolment: a code that is not 32 lower-case hex digits is refused, and no request is made", code != 0 and "REFUSED" in said
              and "enrolment code" in said and not (uz / "certs/device.csr").exists(), said)
        u = unit()
        start(u)
        code, said = start(u, "theia")
        q = req_text(u / "security-zone")
        check("enrolment: control: a unit without a code (no pack) makes a request without one", code == 0 and "challengePassword" not in q.stdout
              and f"subject=CN={UNIT}\n" in q.stdout, q.stdout[:400])
        code, said = start(u, "theia-cert")
        check("enrolment: theia-cert before any certificate: nothing to do, nothing started", code == 0 and not started(), said)
        unit_files = {n: (FILES / n).read_text() for n in ("ivx-zone-theia-cert.path", "ivx-zone-theia-cert.service")} \
            if all((FILES / n).exists() for n in ("ivx-zone-theia-cert.path", "ivx-zone-theia-cert.service")) else {}
        check("enrolment: a path unit starts theia-cert when certs/device.crt.laid appears; it runs after the zone's second unit, does not remain, and is before Theia",
              bool(unit_files) and "PathExists=/security-zone/certs/device.crt.laid\n" in unit_files["ivx-zone-theia-cert.path"]
              and "Unit=ivx-zone-theia-cert.service" in unit_files["ivx-zone-theia-cert.path"]
              and "ExecStart=/usr/libexec/ivx/ivx-zone theia-cert" in unit_files["ivx-zone-theia-cert.service"]
              and "RemainAfterExit=yes" not in unit_files["ivx-zone-theia-cert.service"]
              and all(any(x.startswith(w) and "ivx-zone-theia-cert.service" in x for x in (FILES / "theia-supervisor-zone.conf").read_text().splitlines())
                      for w in ("Wants=", "After="))
              and "After=ivx-zone-theia.service" in unit_files["ivx-zone-theia-cert.service"], sorted(unit_files))
        recipe_now = next(FILES.parent.glob("ivx-zone_*.bb")).read_text()
        check("enrolment: the recipe installs and enables the path unit", "ivx-zone-theia-cert.path" in recipe_now
              and "ivx-zone-theia-cert.service ${D}" in recipe_now)

        # --- a unit without a pack: the update server knows it by the identity script's whole answer
        u = unit(answer="mac=52:54:00:12:34:56\n")
        code, said = start(u)
        check("a unit without a pack (mac= only) gets its zone, and its id is that answer", code == 0 and
              (u / "security-zone/id/unit").read_text().strip() == "mac=52:54:00:12:34:56" and
              (u / "security-zone/certs/update.pub").exists(), said)
        (u / "answer").write_text("device_id=" + UNIT + "\n")
        code, said = start(u)
        check("... and refused when it answers another identity later", code != 0 and "REFUSED" in said and "is of the unit" in said, said)
        u = unit(answer="serial=7\nmac=52:54:00:12:34:56\n")
        start(u)
        check("an answer of several lines: sorted, joined by ';'",
              (u / "security-zone/id/unit").read_text().strip() == "mac=52:54:00:12:34:56;serial=7")

        # --- the image's side
        code, said = start(unit(trust=False))
        check("an image built for no fleet: refused, and says why", code != 0 and "IVX_FLEET_TRUST_DIR" in said, said)
        code, said = start(unit(private_in_trust=True))
        check("a private key among the image's fleet files: refused", code != 0 and "private key" in said, said)
        u = unit()
        (u / "security-zone/id").mkdir(parents=True)
        (u / "security-zone/id/lifecycle").write_text("production\n")
        code, said = start(u)
        check("a unit in production with no trust/ is not given one from the image", code != 0 and "signed update" in said, said)
        code, said = start(unit(answer=""))
        check("an identity script that answers nothing: refused", code != 0 and "answers nothing" in said, said)
        code, said = start(unit(device_id=""))
        check("an empty device id and nothing else: refused", code != 0 and "answers nothing" in said, said)

        # --- the unit file: the zone before the programs that need it, and they need it
        svc = (FILES / "ivx-zone.service").read_text()
        check("the zone's unit is not ordered before the shell server's socket (sockets.target comes before basic.target)",
              "sshd.socket" not in [l for l in svc.splitlines() if l.startswith("Before=")][0], svc)
        check("the zone's unit is ordered before the update client and the shell server's key, after the pack",
              all(x in svc for x in ("Before=mender-authd.service mender-updated.service sshdgenkeys.service",
                                     "After=ivx-unit.service")), svc)
        for f in ("mender-authd.conf", "sshd-zone.conf"):
            t = (FILES / f).read_text()
            check(f"{f}: requires the zone", "Requires=ivx-zone.service" in t and "After=ivx-zone.service" in t, t)
        recipe = next(FILES.parent.glob("ivx-zone_*.bb")).read_text()
        tsvc = (FILES / "ivx-zone-theia.service").read_text() if (FILES / "ivx-zone-theia.service").exists() else ""
        check("theia: its unit runs 'ivx-zone theia' after the zone's first unit, which it needs, and before Theia",
              "ExecStart=/usr/libexec/ivx/ivx-zone theia" in tsvc and "Requires=ivx-zone.service" in tsvc
              and "After=ivx-zone.service" in tsvc and "Before=theia-supervisor.service" in tsvc, tsvc)
        check("theia: the zone's first unit does not wait for Theia's key", "theia" not in svc, svc)
        drop = (FILES / "theia-supervisor-zone.conf").read_text() if (FILES / "theia-supervisor-zone.conf").exists() else ""
        check("theia: Theia's supervisor starts after the zone's second unit, and without it too", "Wants=ivx-zone-theia.service" in drop
              and "Requires=" not in drop and "After=ivx-zone-theia.service" in drop, drop)
        passwd = (LAYER / "files/ivx-passwd").read_text()
        group = (LAYER / "files/ivx-group").read_text()
        check("theia: the zone's user has a fixed id of its own, no shell and no home of its own to log into",
              re.search(r"^ivx-zone::(\d+):\1:[^:]*:/security-zone:/sbin/nologin$", passwd, re.M) is not None
              and re.search(r"^ivx-zone::\d+:$", group, re.M) is not None, passwd + group)
        check("theia: the recipe makes the zone's user and installs the second unit, its drop-in and Theia's OpenSSL config",
              "ivx-zone" in recipe.split("USERADD_PARAM")[-1] if "USERADD_PARAM" in recipe else False)
        check("theia: ... and installs them", all(x in recipe for x in ("ivx-zone-theia.service", "theia-supervisor-zone.conf",
                                                                       "openssl-theia.cnf")), recipe)
        check("p11-kit server for Theia's key: the recipe installs its socket and service and com's OpenSSL config, and enables the socket",
              all(x in recipe for x in ("p11-kit-theia.socket ${D}", "p11-kit-theia.service ${D}", "openssl-com.cnf >"))
              and "p11-kit-theia.socket" in recipe.split("SYSTEMD_SERVICE:${PN} =")[1].split("\n")[0], recipe)
        check("nothing of the zone on the unit is Python", "python" not in recipe.split("RDEPENDS")[1].lower() and
              not any(p.read_bytes().startswith(b"#!") and b"python" in p.read_bytes().split(b"\n")[0] for p in FILES.iterdir() if p.is_file()))
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
