"""The image's own mender-update and the layer's own mender.conf: which artifacts it takes.

    python3 host.py RPMS MENDER_ARTIFACT

RPMS is the build's deploy/rpm/corei7_64, MENDER_ARTIFACT the build's native mender-artifact. The update client of the
image runs here from its packages, with the image's libc. The artifacts are written by mender-artifact and signed by
test keys made in the test: the fleet's release key, its spare, a stranger's; and one unsigned. The verdict is where the
install stops: at "Signature verification", or later, at the update module (which writes a mark when it is reached).
The control: the same client with only the release key in its list refuses the spare's artifact.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
LAYER = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "ivx-engine"))
import host as engine_test   # noqa: E402  the engine test's way of finding and unpacking the image's packages

PACKAGES = (*engine_test.BASE, "mender-update", "lmdb", "boost-log", "libboost-thread1.90.0", "libboost-filesystem1.90.0")


def main():
    rpms, artifact = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    wrong = 0

    def check(what, good, said=""):
        nonlocal wrong
        wrong += not good
        print(("PASS " if good else "FAIL ") + what + ("" if good else ": " + " ".join(str(said).split())[-400:]), flush=True)

    with tempfile.TemporaryDirectory() as tmp:
        at = pathlib.Path(tmp)
        root = at / "root"
        root.mkdir()
        for name in PACKAGES:
            cpio = subprocess.run(["rpm2cpio", engine_test.package([rpms], name)], check=True, capture_output=True).stdout
            subprocess.run(["cpio", "-idmu", "--quiet"], cwd=root, input=cpio, check=True)
        lib = root / "usr/lib"
        client = [lib / "ld-linux-x86-64.so.2", "--library-path", lib, root / "usr/bin/mender-update"]
        version = subprocess.run([*client, "--version"], capture_output=True, text=True).stdout.strip()
        print(f"mender-update {version}, from the image's packages")

        plain = {"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"}
        keys = at / "keys"
        keys.mkdir()
        for k in ("release", "spare", "stranger"):
            subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072", "-out", keys / f"{k}.key"],
                           env=plain, check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", keys / f"{k}.key", "-pubout", "-out", keys / f"{k}.pem"], env=plain, check=True)
        (at / "payload").write_text("a payload\n")
        for k in ("release", "spare", "stranger", None):
            sign = ["-k", keys / f"{k}.key"] if k else []
            subprocess.run([artifact, "write", "module-image", "-T", "ivx-test", "-n", f"a-{k}", "-t", "emu", "-o", at / f"{k}.mender",
                            "-f", at / "payload", *sign], check=True, capture_output=True)

        # the layer's own mender.conf, its fleet paths pointed at the test's keys
        conf = json.loads((LAYER / "recipes-mender/mender/files/mender.conf").read_text())
        listed = conf["ArtifactVerifyKeys"]
        check("mender.conf lists the release key and its spare, and no single ArtifactVerifyKey",
              [pathlib.Path(p).name for p in listed] == ["release.pem", "spare.pem"] and "ArtifactVerifyKey" not in conf, conf)

        def install(signed, verify_keys):
            d = at / f"run-{signed}-{len(verify_keys)}"
            (d / "share/modules/v3").mkdir(parents=True)
            (d / "store").mkdir()
            (d / "etc").mkdir()
            module = d / "share/modules/v3/ivx-test"
            module.write_text(f"#!/bin/sh\ntouch {d}/reached\nexit 0\n")
            module.chmod(0o755)
            (d / "store/device_type").write_text("device_type=emu\n")
            c = dict(conf)
            c["ArtifactVerifyKeys"] = [str(keys / pathlib.Path(p).name) for p in verify_keys]
            (d / "etc/mender.conf").write_text(json.dumps(c))
            (d / "etc/fallback.conf").write_text("{}")
            env = {"PATH": os.environ["PATH"], "MENDER_CONF_DIR": str(d / "etc"), "MENDER_DATA_DIR": str(d / "share"),
                   "MENDER_DATASTORE_DIR": str(d / "store")}
            done = subprocess.run([*client, "-c", d / "etc/mender.conf", "-b", d / "etc/fallback.conf", "install", at / f"{signed}.mender"],
                                  env=env, capture_output=True, text=True, timeout=120)
            said = done.stdout + done.stderr
            return (d / "reached").exists() and "Signature verification" not in said, said

        for signed, take in (("release", True), ("spare", True), ("stranger", False), (None, False)):
            taken, said = install(signed, listed)
            who = f"signed by the {signed} key" if signed else "unsigned"
            check(f"{'taken' if take else 'refused'}: an artifact {who}", taken == take and (take or "Signature verification" in said), said)
        taken, said = install("spare", listed[:1])
        check("control: with only the release key listed, the spare's artifact is refused",
              not taken and "Wrong manifest signature" in said, said)
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
