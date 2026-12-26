"""The security zone's first start (ivx-zone), run with the image's own programs against a folder: its layout and modes,
the update client's key made in the engine and judged by Go, and every refusal that keeps a unit from a new identity.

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
import stat
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
LAYER = HERE.parent.parent
FILES = LAYER / "recipes-ivx/ivx-zone/files"
sys.path.insert(0, str(HERE.parent / "ivx-engine"))
import host as engine_test   # noqa: E402  the engine test's own way of unpacking the image's programs

MORE = ("openssh-keygen", "python3-core", "python3-ctypes", "libpython3.14-1.0", "libz1")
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
        for program, extra in (("openssl", ""), ("ssh-keygen", ""), ("python3", f"PYTHONHOME={self.root}/usr ")):
            w = self.bin / program
            w.write_text(f"#!/bin/sh\n{extra and 'export ' + extra}\nexec {lib}/ld-linux-x86-64.so.2 --library-path {lib} "
                         f"{self.root}/usr/bin/{program} \"$@\"\n")
            w.chmod(0o755)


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

        def unit(device_id=UNIT, trust=True, private_in_trust=False):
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
            ident.write_text(f"#!/bin/sh\necho device_id={device_id}\n")
            ident.chmod(0o755)
            cnf = (FILES / "openssl-mender-auth.cnf").read_text().replace("@LIBDIR@", str(lib)).replace("/security-zone", f"{r}/security-zone")
            (r / "openssl.cnf").write_text(cnf)
            return r

        def start(r, **env):
            e = {"PATH": f"{img.bin}:{os.environ['PATH']}", "IVX_ZONE_ROOT": str(r), "IVX_ZONE_IDENTITY": str(r / "identity"),
                 "IVX_ZONE_OPENSSL_CONF": str(r / "openssl.cnf"), "IVX_ZONE_SOFTHSM": str(img.engine),
                 "IVX_ZONE_LIBEXEC": str(FILES), **env}
            done = subprocess.run(["sh", FILES / "ivx-zone"], env=e, capture_output=True, text=True)
            return done.returncode, done.stdout + done.stderr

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

        # --- every later start: nothing anew
        def kept(z):     # SoftHSM rewrites its token.object (its own bookkeeping) at every login; the keys stay
            return [x for x in tree(z) if not x[0].endswith("/token.object")]
        before = kept(z)
        code, said = start(r)
        after = kept(z)
        check("a second start changes nothing (but SoftHSM's own token.object): the keys and their public halves stay",
              code == 0 and after == before, [x for x in after if x not in before] + ["was:"] + [x for x in before if x not in after])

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
        # cut off before the public half was written: nobody can have announced it, so it is made anew
        (u / "security-zone/certs/update.pub").unlink()
        code, said = start(u)
        check("cut off before the public half was written: made anew, and taken by Go", code == 0 and
              subprocess.run([at / "taker", u / "security-zone/certs/update.pub"], capture_output=True).returncode == 0, said)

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
        code, said = start(unit(device_id=""))
        check("no device id: refused", code != 0 and "no device id" in said, said)
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
