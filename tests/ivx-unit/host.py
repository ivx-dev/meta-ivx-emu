"""ivx-unit in a folder of its own, without root: what it lays, what it refuses, and a power cut at every step.

    python3 host.py IVX        (a checkout of the repository ivx: its ivxemu.unit makes the packs)
"""
import io
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
FILES = HERE.parents[1] / "recipes-ivx/ivx-unit/files"
sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / "integration/emu"))
from ivxemu import unit  # noqa: E402

HOSTS = "127.0.0.1\tlocalhost\n10.0.2.2 docker.mender.io s3.docker.mender.io\n127.0.1.1 board\n"
bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("PASS" if ok else "FAIL", what, "" if ok else more, flush=True)


def root(t, name, pack):
    r = t / name
    for d in ("boot", "etc", "var/lib/mender", "var/lib/ivx"):
        (r / d).mkdir(parents=True)
    (r / "etc/hosts").write_text(HOSTS)
    if pack is not None:
        (r / "boot/ivx-unit.tar").write_bytes(pack)
    return r


def run(r, path=None):
    env = dict(os.environ, IVX_UNIT_ROOT=str(r))
    if path:
        env["PATH"] = f"{path}:{env['PATH']}"
    p = subprocess.run(["sh", str(FILES / "ivx-unit")], env=env, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def tree(r):
    return {str(p.relative_to(r)): (p.read_bytes(), stat.S_IMODE(p.stat().st_mode)) for p in r.rglob("*") if p.is_file()}


def repack(pack, change, sums=True):
    with tarfile.open(fileobj=io.BytesIO(pack)) as t:
        files = {m.name: t.extractfile(m).read() for m in t if m.name != "sums"}
        old = t.extractfile("sums").read()
    change(files)
    if sums:
        return unit._tar(files)
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        for n, b in {**files, "sums": old}.items():
            i = tarfile.TarInfo(n)
            i.size = len(b)
            t.addfile(i, io.BytesIO(b))
    return out.getvalue()


with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    (t / "server.crt").write_text("a certificate\n")
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(t / "maker-key")], check=True)
    make = lambda n, far=False: unit.make(n, "192.0.2.10", units=t / "units", pki_dir=t / "pki", server_crt=t / "server.crt",  # noqa: E731
                                          local_ca=True, far=far, ssh=() if far else [t / "maker-key.pub"])
    ident, other = make("one"), make("two")
    pack = (t / "units/one/ivx-unit.tar").read_bytes()
    code_one = (t / "units/one/enrol-code").read_bytes()

    r = root(t, "good", pack)
    code, said = run(r)
    whole = tree(r)
    want = {"etc/hosts": 0o644, "var/lib/mender/device-id": 0o644, "var/lib/ivx/made": 0o644, "etc/ssh/ivx-keys/root": 0o600,
            "usr/local/share/ca-certificates/mender/server.crt": 0o444, "security-zone/import/enrol-code": 0o400}
    check("a pack is laid, with its modes, and is gone", code == 0 and {k: v[1] for k, v in whole.items()} == want, (code, said, {k: oct(v[1]) for k, v in whole.items()}))
    check("no update key is laid: the unit makes its own in the security zone", not (r / "var/lib/mender/mender-agent.pem").exists())
    check("no key or certificate for Theia is laid: the zone makes its key, a station lays the certificate",
          not (r / "etc/theia").exists() and not any("theia" in k for k in whole))
    check("the enrolment code goes to the zone alone, as the pack has it, root-only in a root-only folder",
          whole.get("security-zone/import/enrol-code", (None,))[0] == code_one and (r / "security-zone/import").is_dir()
          and stat.S_IMODE((r / "security-zone/import").stat().st_mode) == 0o700)
    check("the unit is the pack's", whole.get("var/lib/mender/device-id", (b"",))[0].decode().strip() == ident)
    check("no key and no code is said", "PRIVATE" not in said and code_one.decode().strip() not in said and ident in said, said)
    check("the server's name has the pack's address alone", whole["etc/hosts"][0].decode() ==
          "127.0.0.1\tlocalhost\n127.0.1.1 board\n192.0.2.10 docker.mender.io s3.docker.mender.io\n", whole["etc/hosts"][0])
    check("a second start changes nothing", run(r)[0] == 0 and tree(r) == whole)
    (r / "boot/ivx-unit.tar").write_bytes(pack)
    check("the same pack again: the same unit", run(r)[0] == 0 and tree(r) == whole)
    (r / "boot/ivx-unit.tar").write_bytes((t / "units/two/ivx-unit.tar").read_bytes())
    check("another pack: another unit", run(r)[0] == 0 and tree(r)["var/lib/mender/device-id"][0].decode().strip() == other)

    r = root(t, "none", None)
    code, said = run(r)
    check("no pack: nothing is changed", code == 0 and list(tree(r)) == ["etc/hosts"], said)
    hook = r / "usr/libexec/ivx/ivx-unit-fetch"
    hook.parent.mkdir(parents=True)
    hook.write_text(f"#!/bin/sh\ncp {t}/units/one/ivx-unit.tar $1\n")
    hook.chmod(0o755)
    code, said = run(r)
    check("no pack, and a step that fetches one", code == 0 and (r / "var/lib/mender/device-id").read_text().strip() == ident, said)

    def drop(f): f.pop("server.crt")
    def more(f): f["authorized_keys"] = b"x"
    def torn(f): f["enrol-code"] = f["enrol-code"][:-5] + b"\n"
    def brought(f): f["mender.pem"] = b"-----BEGIN PRIVATE KEY-----\nnot one\n-----END PRIVATE KEY-----\n"
    def name(f): f["device-id"] = b"x; reboot\n"
    def serv(f): f["server"] = b"192.0.2.10 docker.mender.io\n6.6.6.6 localhost\n"
    for what, p in {"a file is missing": repack(pack, drop), "a file too many": repack(pack, more), "a torn key": repack(pack, torn, sums=False),
                    "no device id": repack(pack, name), "two lines for the hosts": repack(pack, serv), "half a pack": pack.rstrip(b"\0")[:len(pack.rstrip(b"\0")) // 2],     # half of its data, not of the tar's zero padding
                    "a pack that brings an update key": repack(pack, brought), "no tar": b"x" * 4096}.items():
        r = root(t, what.replace(" ", "-"), p)
        code, said = run(r)
        check(f"refused, nothing changed: {what}", code == 1 and set(tree(r)) == {"etc/hosts", "boot/ivx-unit.tar"} and tree(r)["etc/hosts"][0].decode() == HOSTS, (code, said, list(tree(r))))

    r = root(t, "brought-key-why", repack(pack, brought))
    code, said = run(r)
    check("a pack that brings an update key is refused, and says why: the unit makes its own", code == 1 and "update key" in said, said)

    # Theia's identity: the default pack brings an enrolment code and nothing of Theia; a far pack, named so, its key and certificate.
    far_id = make("far-one", far=True)
    farp = (t / "units/far-one/ivx-unit.tar").read_bytes()
    with tarfile.open(fileobj=io.BytesIO(farp)) as tf:
        far_files = {m.name: tf.extractfile(m).read() for m in tf}
    r = root(t, "far", farp)
    code, said = run(r)
    ft = tree(r)
    check("far: the pack's key and certificate go to the zone alone, root-only in a root-only folder; no code, nothing in /etc/theia",
          code == 0 and ft.get("security-zone/import/theia.key") == (far_files["theia.key"], 0o400)
          and ft.get("security-zone/import/theia.crt") == (far_files["theia.crt"], 0o400)
          and "security-zone/import/enrol-code" not in ft and not (r / "etc/theia").exists()
          and stat.S_IMODE((r / "security-zone/import").stat().st_mode) == 0o700, (code, said, sorted(ft)))
    check("far: the unit is the pack's; no key is said", ft.get("var/lib/mender/device-id", (b"",))[0].decode().strip() == far_id and "PRIVATE" not in said, said)
    r = root(t, "far-then-default", farp)
    run(r)
    (r / "boot/ivx-unit.tar").write_bytes(pack)
    code, said = run(r)
    check("a default pack after a far one: no key of the far one is left for the zone",
          code == 0 and set(k for k in tree(r) if k.startswith("security-zone/")) == {"security-zone/import/enrol-code"}, (code, said, sorted(tree(r))))

    def code_upper(f): f["enrol-code"] = f["enrol-code"].upper()
    def code_short(f): f["enrol-code"] = f["enrol-code"][1:]
    def code_two(f): f["enrol-code"] = f["enrol-code"] * 2
    def code_none(f): f.pop("enrol-code")
    def unflagged(f): f.update({k: far_files[k] for k in ("theia.key", "theia.crt")})
    def old_kind(f): f.update({k: far_files[k] for k in ("theia.key", "theia.crt")}); f["theia-ca.crt"] = far_files["theia.crt"]; f.pop("enrol-code")
    def far_code(f): f["enrol-code"] = code_one
    def far_other(f): f["far"] = (other + "\n").encode()
    def far_nocrt(f): f.pop("theia.crt")
    def far_unflagged(f): f.pop("far")
    for what, p, needle in (("a default pack without an enrolment code", repack(pack, code_none), "enrolment code"),
                            ("an enrolment code in capitals", repack(pack, code_upper), "enrolment code"),
                            ("an enrolment code of 31 digits", repack(pack, code_short), "enrolment code"),
                            ("an enrolment code of two lines", repack(pack, code_two), "enrolment code"),
                            ("a key for Theia in a pack that is not named far", repack(pack, unflagged), "far"),
                            ("a pack of before (theia.key, theia.crt, theia-ca.crt)", repack(pack, old_kind), "far"),
                            ("a far pack with an enrolment code", repack(farp, far_code), "enrolment code"),
                            ("a far pack named for another unit", repack(farp, far_other), "far"),
                            ("a far pack without its certificate", repack(farp, far_nocrt), "theia.crt"),
                            ("a far pack's key without the name far", repack(farp, far_unflagged), "far")):
        r = root(t, "theia-" + what.replace(" ", "-").replace("(", "").replace(")", "").replace(",", ""), p)
        code, said = run(r)
        check(f"refused, says why, nothing changed: {what}", code == 1 and needle in said and set(tree(r)) == {"etc/hosts", "boot/ivx-unit.tar"}
              and "PRIVATE" not in said and code_one.decode().strip() not in said, (code, said, sorted(tree(r))))

    # The board's own Wi-Fi: laid as ConnMan keeps it, and the wireless switched on where nothing was said yet.
    service = "wifi_020000000001_" + "Invented".encode().hex() + "_managed_psk"
    (t / "kept" / service).mkdir(parents=True)
    (t / "kept" / service / "settings").write_text(f"[{service}]\nName=Invented\nPassphrase=not-a-real-one\nConfig.file=x\n")
    unit.wifi("two", t / "kept", units=t / "units")
    make("two")
    wifi = (t / "units/two/ivx-unit.tar").read_bytes()
    r = root(t, "wifi", wifi)
    code, said = run(r)
    air, net, say = tree(r), f"var/lib/connman/{service}/settings", "var/lib/connman/settings"
    check("the Wi-Fi is laid, 0600 in 0700, and nothing else is different", code == 0 and set(air) == set(want) | {net, say} and
          air[net] == (f"[{service}]\nName=Invented\nPassphrase=not-a-real-one\n".encode(), 0o600) and air[say][1] == 0o600 and
          stat.S_IMODE((r / net).parent.stat().st_mode) == 0o700, (code, sorted(air)))
    check("the wireless is switched on, the cable too", b"[Wired]\nEnable=true\n\n[WiFi]\nEnable=true" in air[say][0])
    check("no password is said", "not-a-real" not in said and "Invented" not in said, said)
    r = root(t, "wifi-said", wifi)
    (r / "var/lib/connman").mkdir()
    (r / say).write_text("[WiFi]\nEnable=false\n")
    check("what was said on the unit stays", run(r)[0] == 0 and (r / say).read_text() == "[WiFi]\nEnable=false\n" and (r / net).exists())
    def away(f): f["wifi/../../x/settings"] = b"x"
    def odd(f): f["wifi/wifi_0_00_managed_psk/settings"] = b"x"
    def two(f): f[f"wifi/{service}/more"] = b"x"
    for what, change in {"a network outside its folder": away, "a network with no address": odd, "more in a network's folder": two}.items():
        r = root(t, what.replace(" ", "-"), repack(wifi, change))
        code, said = run(r)
        check(f"refused, nothing changed: {what}", code == 1 and set(tree(r)) == {"etc/hosts", "boot/ivx-unit.tar"}, (code, said, sorted(tree(r))))
    whole, pack = air, wifi                                   # the power cuts below are with it

    # Who enters by SSH: the pack's bare ed25519 keys; without them nobody.
    def pub(kind="ed25519"):
        k = t / f"key-{len(list(t.glob('key-*')))}"
        subprocess.run(["ssh-keygen", "-q", "-t", kind, "-N", "", "-C", "", "-f", str(k)], check=True)
        return k.with_name(k.name + ".pub").read_text().strip()
    a, b, laid = pub(), pub(), "etc/ssh/ivx-keys/root"
    keyed = lambda *lines: repack(wifi, lambda f: f.update({"ssh-keys": "".join(x + "\n" for x in lines).encode()}))  # noqa: E731
    r = root(t, "keys", keyed(a, b))
    code, said = run(r)
    check("two keys are laid as they are, 0600", code == 0 and tree(r).get(laid) == (f"{a}\n{b}\n".encode(), 0o600) and set(tree(r)) == set(air), (code, said))
    (r / "boot/ivx-unit.tar").write_bytes(repack(wifi, lambda f: f.pop("ssh-keys")))
    check("a later pack without keys: nobody enters any more", run(r)[0] == 0 and laid not in tree(r))
    for what, lines in {"a command before the key": (f'command="id" {a}',), "an address before the key": (f'from="192.0.2.0/24" {a}',), "a comment after the key": (a + " somebody",),
                        "an RSA key": (pub("rsa"),), "an ECDSA key": (pub("ecdsa"),), "a good key and one with an option": (a, f"no-pty {b}"),
                        "an authority": (f"cert-authority {a}",), "an empty line": (a, ""), "no key": ()}.items():
        r = root(t, what.replace(" ", "-"), keyed(*lines))
        code, said = run(r)
        check(f"refused, nothing changed: {what}", code == 1 and set(tree(r)) == {"etc/hosts", "boot/ivx-unit.tar"} and "AAAA" not in said, (code, said, sorted(tree(r))))
    pack = keyed(a)
    r = root(t, "whole", pack)
    assert run(r)[0] == 0
    whole = tree(r)

    # The power goes at the n-th file put in place (mv) or before the pack is removed (rm of it): the next start ends as the first test did.
    real_mv, real_rm = shutil.which("mv"), shutil.which("rm")
    seen = 0
    for n in range(1, 40):
        r, b = root(t, f"cut{n}", pack), t / f"bin{n}"
        b.mkdir()
        for tool, real in (("mv", real_mv), ("rm", real_rm)):
            (b / tool).write_text(f"#!/bin/sh\nc=$(cat {b}/n 2>/dev/null || echo 0); c=$((c+1)); echo $c > {b}/n\n[ $c -lt {n} ] || {{ kill -9 $PPID; exit 1; }}\nexec {real} \"$@\"\n")
            (b / tool).chmod(0o755)
        if run(r, b)[0] == 0:
            break
        seen += 1
        code, said = run(r)
        left = {k: v for k, v in tree(r).items() if not k.endswith(".ivx-new") and not k.startswith("var/lib/ivx/unit.new")}
        if code or left != whole or any(k.startswith("boot/") for k in tree(r)):
            check(f"a power cut at step {n}", False, (code, said, sorted(left)))
    check(f"a power cut at each of {seen} steps: the next start ends whole", seen >= 8)
print("ALL GOOD" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
