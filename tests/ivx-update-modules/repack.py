"""Another build of a package without a build: the same files and scriptlets under another release, for the tests of ivx-bundle.

    make(IN.rpm, OUT folder, release, requires={name: version-release}, replace={path: bytes})

requires: these of its requirements ask for exactly that build. replace: what the files at these paths hold instead.
"""
import pathlib
import subprocess
import tempfile

TAGS = {"pre": "PREIN", "post": "POSTIN", "preun": "PREUN", "postun": "POSTUN"}


def ask(rpm, form):
    return subprocess.run(["rpm", "-qp", "--qf", form, str(rpm)], check=True, capture_output=True, text=True).stdout


def make(rpm, out, release, requires=(), replace=()):
    requires, replace = dict(requires), dict(replace)
    name, version, arch = ask(rpm, "%{NAME} %{VERSION} %{ARCH}").split()
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        (t / "root").mkdir()
        cpio = subprocess.run(["rpm2cpio", str(rpm)], check=True, capture_output=True).stdout
        subprocess.run(["cpio", "-idm", "--quiet", "--no-absolute-filenames"], cwd=t / "root", input=cpio, check=True, capture_output=True)
        for path, data in replace.items():
            f = t / "root" / path.lstrip("/")
            assert f.is_file(), f"{name} has no {path}"
            mode = f.stat().st_mode
            f.chmod(0o755)
            f.write_bytes(data)
            f.chmod(mode)
        files = []
        for line in ask(rpm, "[%{FILEMODES:octal}|%{FILEUSERNAME}|%{FILEGROUPNAME}|%{FILEFLAGS:fflags}|%{FILENAMES}\\n]").splitlines():
            mode, user, group, flags, path = line.split("|", 4)
            kind = "%dir " if mode.startswith("04") else "%config " if "c" in flags else ""
            attr = "" if mode.startswith("12") else f"%attr({mode[-4:]},{user},{group}) "
            files.append(f'{attr}{kind}"{path}"')
        needs = {n for n in ask(rpm, "[%{REQUIRENAME}\\n]").splitlines() if not n.startswith(("rpmlib(", "config("))}
        spec = [f"Name: {name}", f"Version: {version}", f"Release: {release}", "Summary: repacked for a test", "License: as before", "AutoReqProv: no"]
        spec += [f"Requires: {n} = {requires[n]}" if n in requires else f"Requires: {n}" for n in sorted(needs)]
        spec += [f"Provides: {p}" for p in sorted(set(ask(rpm, "[%{PROVIDENAME}\\n]").splitlines()) - {name, f"{name}({arch})"}) if "(" not in p or p.startswith("lib")]
        spec += ["%description", "x", "%install", f"cp -a {t}/root/. %{{buildroot}}/"]
        for part, tag in TAGS.items():
            text = ask(rpm, f"%{{{tag}}}")
            if text != "(none)":
                spec += [f"%{part}", text.replace("%", "%%")]
        (t / "x.spec").write_text("\n".join([*spec, "%files", *files]) + "\n")
        r = subprocess.run(["rpmbuild", "-bb", "--quiet", "--target", "noarch" if arch == "noarch" else "x86_64", "--define", f"_topdir {t}/b",
                            "--define", f"_rpmdir {t}/out", "--define", "_rpmfilename %{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm",
                            "--define", "__os_install_post %{nil}", "--define", "debug_package %{nil}", "--define", "_build_id_links none",
                            "--define", "_binary_payload w6.gzdio", str(t / "x.spec")], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-1500:]
        made = next((t / "out").glob("*.rpm"))
        pathlib.Path(out).mkdir(parents=True, exist_ok=True)
        to = pathlib.Path(out) / made.name
        to.write_bytes(made.read_bytes())
        return to
