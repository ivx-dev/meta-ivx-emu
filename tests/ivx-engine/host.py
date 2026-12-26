"""A key that is made in the security engine leaves it only as a public half that the update server takes.

    python3 host.py RPMS [--engine FOLDER]

RPMS is the folder of the built x86-64 packages (tmp/deploy/rpm/corei7_64). FOLDER, when named, has other packages of the engine
(softhsm, pkcs11-provider, p11-kit), looked at in place of those in RPMS. The image's own programs run out of an unpacked folder: no
guest, no root, and nothing of this machine's OpenSSL but the last check of a signature. It needs Go, rpm2cpio and cpio. It takes a few seconds.

What it guards: pkcs11-provider 1.2 as released writes the curve's numbers into a public key in place of its name. Go refuses that, and so
does the update server; Python and OpenSSL take it without a word, so that nobody would see it here. The layer's recipe carries the
project's own change (3deadf97, in its release 1.3.0). A provider without it fails here.
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ENGINE = ("softhsm", "pkcs11-provider", "p11-kit")
# what these programs need of the image, by the packages' names
BASE = ("libc6", "libgcc1", "libstdc++6", "libcrypto3", "libssl3", "openssl-bin", "libsqlite3-0", "libffi8", "libz1", "libreadline8", "libtinfo5")
PIN = "1234"            # of a token that lives as long as this test


def package(folders, name):
    for folder in folders:
        found = [f for f in folder.glob(name + "-[0-9]*.rpm") if re.fullmatch(re.escape(name) + r"-[0-9][^-]*-r[^-]*\.rpm", f.name)]
        if len(found) > 1:
            sys.exit(f"{folder} has {name} more than once: {sorted(f.name for f in found)}")
        if found:
            return found[0]
    sys.exit(f"no package {name} in {' or '.join(map(str, folders))}")


class Unit:
    """the image's programs, with a token of their own"""

    def __init__(self, at, rpms, engine):
        self.at, self.root = at, at / "root"
        self.root.mkdir()
        for name in ENGINE + BASE:
            rpm = package([engine, rpms] if engine and name in ENGINE else [rpms], name)
            cpio = subprocess.run(["rpm2cpio", rpm], check=True, capture_output=True).stdout
            subprocess.run(["cpio", "-idmu", "--quiet"], cwd=self.root, input=cpio, check=True)
        lib = self.root / "usr/lib"
        self.engine = lib / "softhsm/libsofthsm2.so"
        (at / "tokens").mkdir()
        (at / "pin").write_text(PIN + "\n")
        (at / "softhsm.conf").write_text(
            f"directories.tokendir = {at}/tokens\nobjectstore.backend = file\n"
            "slots.mechanisms = -CKM_ECDSA_SHA1,CKM_ECDSA_SHA224,CKM_ECDSA_SHA256,CKM_ECDSA_SHA384,CKM_ECDSA_SHA512\n")
        (at / "openssl.cnf").write_text(
            "openssl_conf = all\n[all]\nproviders = both\n[both]\ndefault = plain\npkcs11 = engine\n[plain]\nactivate = 1\n"
            f"[engine]\nmodule = {lib}/ossl-modules/pkcs11.so\npkcs11-module-path = {self.engine}\nactivate = 1\n"
            "[req]\ndistinguished_name = none\n[none]\n")
        self.env = {"PATH": os.environ["PATH"], "SOFTHSM2_CONF": f"{at}/softhsm.conf", "OPENSSL_CONF": f"{at}/openssl.cnf",
                    "OPENSSL_MODULES": f"{lib}/ossl-modules"}

    def run(self, program, *args):
        lib = self.root / "usr/lib"
        done = subprocess.run([lib / "ld-linux-x86-64.so.2", "--library-path", lib, self.root / "usr/bin" / program, *args],
                              cwd=self.at, env=self.env, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rpms", type=pathlib.Path)
    ap.add_argument("--engine", type=pathlib.Path)
    a = ap.parse_args()
    go = shutil.which("go") or shutil.which("go", path="/usr/local/go/bin")
    for tool, there in (("go", go), ("rpm2cpio", shutil.which("rpm2cpio")), ("cpio", shutil.which("cpio"))):
        if not there:
            sys.exit(f"{tool} is not here: nothing was tested")
    wrong = 0

    def check(what, good, said=""):
        nonlocal wrong
        wrong += not good
        print(("PASS " if good else "FAIL ") + what + ("" if good else ": " + " ".join(said.split())[-300:]), flush=True)
        return good

    with tempfile.TemporaryDirectory() as tmp:
        at = pathlib.Path(tmp)
        unit = Unit(at, a.rpms.resolve(), a.engine and a.engine.resolve())
        subprocess.run([go, "build", "-o", at / "taker", HERE / "taker.go"], check=True, cwd=at,
                       env={**os.environ, "GO111MODULE": "off", "GOTOOLCHAIN": "local", "GOCACHE": str(at / "gocache")})

        def taken(name):
            done = subprocess.run([at / "taker", at / name], capture_output=True, text=True)
            return done.returncode == 0, done.stdout + done.stderr

        code, said = unit.run("softhsm2-util", "--module", unit.engine, "--init-token", "--free", "--label", "unit", "--pin", PIN, "--so-pin", "5678")
        if not check("the engine has a token", code == 0, said):
            return 1
        by_pin = f"pkcs11:token=unit;object=update?pin-source=file:{at}/pin"
        unit.run("openssl", "genpkey", "-propquery", "provider=pkcs11", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
                 "-pkeyopt", f"pkcs11_uri:{by_pin}", "-out", "made")        # it cannot write the key out and says so: the next line tells
        code, said = unit.run("openssl", "pkey", "-in", by_pin, "-pubout", "-out", "public")
        if not check("a key is made in it, and its public half comes out", code == 0 and (at / "public").exists(), said):
            return 1
        check("the update server takes the public half: the curve is there by its name", *taken("public"))
        code, said = unit.run("openssl", "req", "-new", "-key", by_pin, "-subj", "/CN=unit", "-out", "request")
        check("a certificate request is made with it", code == 0, said)
        check("Go takes the request, the curve by its name, and its signature", *taken("request"))
        (at / "text").write_text("an update\n")
        code, said = unit.run("openssl", "dgst", "-sha256", "-sign", by_pin, "-out", "signature", "text")
        plain = {"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"}
        verify = ["openssl", "dgst", "-sha256", "-verify", at / "public", "-signature", at / "signature"]
        check("a signature by it verifies without the engine", code == 0 and subprocess.run([*verify, at / "text"], env=plain, capture_output=True).returncode == 0, said)
        (at / "other").write_text("another update\n")
        check("and not over another text", subprocess.run([*verify, at / "other"], env=plain, capture_output=True).returncode != 0)
        unit.run("openssl", "pkey", "-in", by_pin, "-out", "private")
        out = [f for f in ("made", "private") if (at / f).exists() and re.search(r"BEGIN (EC )?PRIVATE KEY", (at / f).read_text())]
        check("the private key does not come out", not out, str(out))
        # the check itself: Go must be able to say no
        subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-param_enc", "explicit", "-noout", "-out", at / "long.key"], env=plain, check=True, capture_output=True)
        subprocess.run(["openssl", "ec", "-in", at / "long.key", "-param_enc", "explicit", "-pubout", "-out", at / "long"], env=plain, check=True, capture_output=True)
        check("control: a public half with the curve's numbers is refused", not taken("long")[0], "it was taken")
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
