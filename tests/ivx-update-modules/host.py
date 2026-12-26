"""ivx-bundle on the build machine: the module itself and the real rpm in a small root of their own; systemd and Theia are played.

    python3 host.py            every case; then each rule taken away in turn, and its case must fail
    python3 host.py CASE       one, with what the module said
    IVX=<ivx checkout>         vehicle-domains too, against the ledger there

Needs bwrap, rpm and rpmbuild. A power cut is kill -9 of all that runs there, out of a package's own scriptlet: what the disk had not
written yet is not lost by that, as it would be in a car.
"""
import base64
import concurrent.futures
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
FILES = HERE.parents[1] / "recipes-mender/ivx-update-modules/files"
MODULE = (FILES / "ivx-bundle").read_text()
LIST = FILES / "ivx-bundle-list"
# The rights that the news have in each version, and whose the played car's domains are.
RIGHTS = "group:theia read:Vehicle.Speed actuate:Vehicle.Cabin.News.A"
DOMAINS = "# played\nsets Vehicle.Cabin.News news\nsets Vehicle.Cabin.Radio radio\nreads Vehicle.Place maps\n"
WIDER = "# more\ngroup:theia\nread:Vehicle.Speed read:Vehicle.Cabin.*\nactuate:Vehicle.Cabin.News.A # and\nactuate:Vehicle.Cabin.News.B\n"
WRONG = {"others": "actuate:Vehicle.Cabin.Radio.A", "nobodys": "actuate:Vehicle.Cabin.Newspaper", "above": "actuate:Vehicle.Cabin.*", "place": "read:Vehicle.Place.Latitude",
         "aboveplace": "read:Vehicle.*", "hidden": "read:Vehicle.*.Latitude", "all": "read", "provides": "provide:Vehicle.Cabin.News.A", "quote": 'read:Vehicle.A","x":"', "nogroup": "group:others read:Vehicle.A", "empty": "# none"}

FOLDER = ("/usr/lib/tmpfiles.d/ivx-plugin-maps.conf", "# maps\nd /var/lib/ivx-plugin-state 0755 root root -\nd /var/lib/ivx-plugin-state/maps 0750 theia theia -")

QT = "libQt6Core.so.6(Qt_6_PRIVATE_API)(64bit)"        # all that rpm knows of it, in every Qt 6

WAITS = (("/usr/lib/udev/rules.d/90-maps.rules", "# x"), ("/usr/lib/systemd/system/maps.path", "[Path]"), ("/usr/share/wireplumber/scripts/ivx/x.lua", "-- x"))

PLAYED = {
    # A program says in its own file how it does: good, bad (does not run), flaps (another process at each look),
    # dark (no Home), dies (systemd starts it again and again), failed (systemd gave it up), falls (a Theia group that restarts and restarts), late (up only after a few looks, and Theia's groups take long).
    "systemctl": r"""#!/bin/sh
P=/var/play; [ -z "$SYSTEMD_OFFLINE" ] || exit 0
how() { cat /usr/libexec/ivx/${1%.service} 2>/dev/null || echo gone; }
for u in "$@"; do :; done
case "$1" in
daemon-reload) if [ -e $P/cut-start ]; then rm $P/cut-start; kill -9 -1; fi ;;
is-enabled) [ "$u" != off.service ] ;;
start | try-restart) echo "$*" >> $P/begun ;;
restart) shift; for u in "$@"; do echo $(($(cat $P/$u 2>/dev/null || echo 0) + 1)) > $P/$u; done ;;
is-active) case "$(how $u)" in *bad*|*dies*|*failed*|gone) exit 3 ;; *late*) echo x >> $P/$u.looks; [ $(wc -l < $P/$u.looks) -gt 3 ] ;; esac ;;
is-failed) case "$(how $u)" in *failed*) ;; *) exit 1 ;; esac ;;
show) case "$(how $u)" in *flaps*|*dies*) echo $(($(cat $P/$u) + 1)) > $P/$u ;; esac; echo "MainPID=$(cat $P/$u)"; echo "NRestarts=$(cat $P/$u)" ;;
esac
""",
    "journalctl": r"""#!/bin/sh
grep -q dark /usr/libexec/ivx/ivx-system-ui || echo "ivx-system-ui: home shown"
""",
    "theia-tree": r"""#!/bin/sh
[ "$1" != list ] || echo list >> /var/asked
[ "$2" != --check ] || echo "$(date +%s%N) $3" >> /var/asked
echo "$*" >> /var/play/tree
[ ! -e /var/play/gives-up ] || [ "$2" != --check ] || { mv /var/play/gives-up /var/play/away; exit 1; }
[ ! -e /var/play/away-first ] || [ "$1" != reload ] || [ -n "$2" ] || { mv /var/play/away-first /var/play/away; exit 3; }
[ ! -e /var/play/away ] || { [ "$1" != list ] || echo >> /var/play/away; [ $(wc -l < /var/play/away) -lt 5 ] || rm /var/play/away; exit 3; }
[ ! -e /var/play/away-again ] || [ "$2" != --check ] || { mv /var/play/away-again /var/play/away; exit 3; }
[ "$2" = --check ] || exit 0
! grep -q late /usr/libexec/ivx/ivx-system-ui || /usr/bin/sleep 3
# theia-tree's own words (platform/supervisor/tree/theia_tree.cc)
! grep -q falls /usr/libexec/ivx/$3 2>/dev/null || { echo "theia-tree: $3: no 10 s without a restart within 60 s" >&2; exit 1; }
[ -e /usr/lib/theia/tree.d/$3.json ] && ! grep -q bad /usr/libexec/ivx/$3 || { echo "theia-tree: $3: '$3' does not run within 60 s" >&2; exit 1; }
""",
}
PLAYED["theia-state"] = """#!/bin/sh
echo x >> /var/play/asked
s=$(cat /var/play/car)
[ "$s" != later ] || { [ $(wc -l < /var/play/asked) -gt 2 ] && s=PARKED; }
[ "$s" = "$2" ]
"""
PLAYED["systemd-tmpfiles"] = """#!/bin/sh
[ "$1" = --create ] && shift || exit 1
for f in "$@"; do while read -r kind folder more; do [ "$kind" != d ] || mkdir -p "$folder"; done < /usr/lib/tmpfiles.d/$f || exit 1; done
"""
PLAYED["udevadm"] = '#!/bin/sh\necho "udev $1" >> /var/play/begun\n'
PLAYED["sleep"] = "#!/bin/sh\nexec /usr/bin/sleep 0.2\n"
CUT = "if [ -e /var/play/%s ]; then rm /var/play/%s; kill -9 -1; fi"


def package(out, name, version, how="good", needs="", files=(), gives=""):
    """An .rpm with one program, which says how it does, and what a package of its kind has."""
    root = out / f"src-{name}-{version}"
    texts = dict(f for f in files if isinstance(f, tuple))
    files = [f for f in files if not isinstance(f, tuple)]
    files = {f"/usr/libexec/ivx/{f}": f"{version} {how}" for f in [name]} | texts | {f: version + ("\ntitle: The " + name.removeprefix("ivx-plugin-") if f.endswith("yaml") else "") for f in files}
    for f, text in files.items():
        (root / f[1:]).parent.mkdir(parents=True, exist_ok=True)
        (root / f[1:]).write_text(text + "\n")
    spec = out / f"{name}-{version}.spec"
    cut = f"cut-{name}-{version}"
    spec.write_text(f"Name: {name}\nVersion: {version}\nRelease: r0\nSummary: x\nLicense: x\nBuildArch: noarch\n"
                    + "".join(f"Requires: {n}\n" for n in needs.split(",") if n)
                    + "".join(f"Provides: {n}\n" for n in gives.split(",") if n)
                    + ("Provides: /bin/sh\n" if name == "theia-runtime" else "")      # some package of the car has it
                    + f"%description\nx\n%install\nmkdir -p %{{buildroot}}\ncp -r {root}/. %{{buildroot}}/\n"
                    f"%post\n{CUT % (cut, cut)}\n" + (f"/car/systemctl restart {name}.service || true\n" if unit(name) in files else "") + "%files\n" + "\n".join(files) + "\n"
                    + ("/usr/share/ivx/plugins/" + name.removeprefix("ivx-plugin-") + "\n" if name.startswith("ivx-plugin-") and not name.endswith("-set") else ""))
    r = subprocess.run(["rpmbuild", "-bb", "--quiet", "--define", f"_topdir {out}/b-{name}-{version}", "--define", f"_rpmdir {out}/rpms", str(spec)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out / "rpms/noarch" / f"{name}-{version}-r0.noarch.rpm"


# The applier as the audio service brings it, played: a zone that it can find is taken.
APPLY = """#!/bin/sh
[ "$1" = --check ] || exit 0
z=$(cat /etc/ivx/target.d/zone 2>/dev/null) || exit 1
[ "$z" != Nowhere/Bad ]
"""


def config(out, name, version, kind="ivx-emu", zone="Europe/Somewhere", more=(), script=False, program=None, link=None):
    """A configuration package, as meta-ivx's class ivx-config makes it: data only, in its places. The arguments make wrong ones."""
    root = out / f"src-{name}-{version}"
    files = {"/etc/ivx/target.d/target.json": json.dumps({"schema": 1, "target": name.removeprefix("ivx-config-"), "device_type": kind, "settings": ["zone"]}),
             "/etc/ivx/target.d/zone": zone, **dict(more)}
    if program:
        files[program] = "#!/bin/sh"
    for f, text in files.items():
        (root / f[1:]).parent.mkdir(parents=True, exist_ok=True)
        (root / f[1:]).write_text(text + "\n")
    spec = out / f"{name}-{version}.spec"
    spec.write_text(f"Name: {name}\nVersion: {version}\nRelease: r0\nSummary: x\nLicense: x\nBuildArch: noarch\nProvides: ivx-config\nConflicts: ivx-config\n"
                    f"%description\nx\n%install\nmkdir -p %{{buildroot}}\ncp -r {root}/. %{{buildroot}}/\n"
                    + (f"ln -s {link} %{{buildroot}}/etc/ivx/target.d/linked\n" if link else "")
                    + ("%post\ntrue\n" if script else "")
                    + "%files\n" + "\n".join(f"%attr(0755,root,root) {f}" if f == program else f for f in files)
                    + ("\n/etc/ivx/target.d/linked" if link else "") + "\n")
    r = subprocess.run(["rpmbuild", "-bb", "--quiet", "--define", f"_topdir {out}/b-{name}-{version}", "--define", f"_rpmdir {out}/rpms", str(spec)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out / "rpms/noarch" / f"{name}-{version}-r0.noarch.rpm"


def unit(name):
    return f"/usr/lib/systemd/system/{name}.service"


def plugin(out, name, version, how="good", *more):      # version 1.x is for the shell 1
    return package(out, f"ivx-plugin-{name}", version, how, f"ivx-system-ui = {version.split('.')[0]}",
                   [f"/usr/share/ivx/plugins/{name}/plugin.yaml", f"/usr/lib/theia/tree.d/ivx-plugin-{name}.json", *more])


class Shop:
    """The packages and bundles of all cases, made once."""

    def __init__(self, out):
        self.out = out
        for d in (out, *(out / k for k in ("wider", "core", *WRONG))):
            (d / "rpms/noarch").mkdir(parents=True)      # or two rpmbuilds make it at once, and one fails
        jobs = {}
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            for v, ui, core, radio in (
                    ("1", "good", "good", "good"), ("2", "good", "good", "good"), ("3", "good", "good", "bad"), ("4", "dark", "good", "good"),
                    ("5", "good", "flaps", "good"), ("6", "good", "bad", "good"), ("7", "late", "good", "good"), ("8", "good", "dies", "good"), ("9", "good", "failed", "good"), ("10", "good", "good", "falls")):
                jobs["ui" + v] = pool.submit(package, out, "ivx-system-ui", v, ui, "", [unit("ivx-system-ui")])
                jobs["core" + v] = pool.submit(package, out, "nina-car-core", v, core, "", [unit("nina-car-core")])
                jobs["radio" + v] = pool.submit(plugin, out, "radio", v, radio)
                jobs["set" + v] = pool.submit(package, out, "ivx-plugin-radio-set", v, "good", "ivx-plugin-radio", [("/etc/ivx/vehicle/radio-set.scope", "group:theia\nactuate:Vehicle.Cabin.Radio.A")])
                jobs["news" + v] = pool.submit(plugin, out, "news", v, "good", ("/etc/ivx/vehicle/news.scope", RIGHTS.replace(" ", "\n")))
            jobs["maps3"] = pool.submit(plugin, out, "maps", "3", "good", FOLDER)
            jobs["maps2"] = pool.submit(plugin, out, "maps", "2", "good", FOLDER, *WAITS)
            for k, scope in {"wider": WIDER, **WRONG}.items():
                jobs["news" + k] = pool.submit(plugin, out / k, "news", "2", "good", ("/etc/ivx/vehicle/news.scope", scope))
            jobs["domains"] = pool.submit(package, out, "ivx-vehicle-domains", "2", "good", "", [("/usr/share/ivx/vehicle-domains", DOMAINS + "sets Vehicle.Cabin.Newspaper news")])
            jobs["strayset"] = pool.submit(package, out / "core", "ivx-plugin-radio-set", "2", "good", "", [("/etc/ivx/vehicle/radio-set.scope", "actuate:Vehicle.Cabin.Radio.A")])
            jobs["corescope"] = pool.submit(package, out / "core", "nina-car-core", "2", "good", "", [unit("nina-car-core"), ("/etc/ivx/vehicle/core.scope", "actuate:Vehicle.Cabin.News.A")])
            jobs["theia"] = pool.submit(package, out, "theia-runtime", "0.3.3")
            for v in ("6.12.0", "6.13.0"):
                jobs["qt" + v] = pool.submit(package, out, "qtbase", v, "good", "", (), QT)
            for v in "12":                      # the first does without the library, and uses what Qt keeps to itself
                jobs["view" + v] = pool.submit(package, out, "ivx-view", v, "good", QT)
                jobs["lib" + v] = pool.submit(package, out, "lib" + v, v)
            jobs["wants"] = pool.submit(package, out, "ivx-wants", "1", "good", "lib1")
            jobs["news1.1"] = pool.submit(plugin, out, "news", "1.1", "good", ("/etc/ivx/vehicle/news.scope", RIGHTS.replace(" ", "\n")))
            jobs["news1.2"] = pool.submit(plugin, out, "news", "1.2", "good", ("/etc/ivx/vehicle/news.scope", WIDER))
            jobs["radio1.1"] = pool.submit(plugin, out, "radio", "1.1", "bad")
            (out / "cfg/rpms/noarch").mkdir(parents=True)
            for k, args in {"emu1": ("ivx-config-emu", "1"), "emu2": ("ivx-config-emu", "2", "ivx-emu", "Europe/Elsewhere"), "pi4": ("ivx-config-pi4-bench", "1", "ivx-pi4"),
                            "badzone": ("ivx-config-emu", "3", "ivx-emu", "Nowhere/Bad"), "other": ("ivx-config-other", "1")}.items():
                jobs["cfg" + k] = pool.submit(config, out / ("cfg" if k == "other" else ""), *args)
            for k, kw in {"script": {"script": True}, "program": {"program": "/etc/ivx/target.d/run"}, "outside": {"more": [("/etc/ivx/elsewhere.conf", "x")]},
                          "link": {"link": "/etc/passwd"}}.items():
                (out / ("cfg" + k) / "rpms/noarch").mkdir(parents=True)
                jobs["cfg" + k] = pool.submit(config, out / ("cfg" + k), "ivx-config-emu", "4", **kw)
            self.rpm = {k: j.result() for k, j in jobs.items()}
        self.bundles = {}
        for v in "123456789":
            self.bundle(v, *(p + v for p in ("ui", "core", "radio", "news")))
        self.bundle("falls", *(p + "10" for p in ("ui", "core", "radio", "news")))
        self.bundle("more", "ui2", "core2", "radio2", "news2", "maps2")
        self.bundle("morebad", "ui3", "core3", "radio3", "news3", "maps3")
        self.bundle("less", "ui2", "core2", "news2")
        self.bundle("lessbad", "ui4", "core4", "news4")
        self.bundle("alone", "ui2")
        self.bundle("bare", "ui1")
        self.bundle("mixed", "ui2", "core2", "radio1", "news2")
        for k in ("wider", *WRONG):
            self.bundle(k, "ui2", "core2", "radio2", "news" + k)
        self.bundle("nonews", "ui2", "core2", "radio2")
        self.bundle("domains", "ui2", "core2", "radio2", "newsnobodys", "domains")
        self.bundle("set", "ui2", "core2", "radio2", "news2", "set2")
        self.bundle("strayset", "ui2", "core2", "radio2", "news2", "strayset")
        self.bundle("corescope", "ui2", "corescope", "radio2", "news2")
        for a in (["genrsa", "-out", "key", "2048"], ["rsa", "-in", "key", "-pubout", "-out", "public"]):
            subprocess.run(["openssl", *a], cwd=out, check=True, capture_output=True)
        one = ("ui1", "core1", "radio1")
        self.bundle("part", *one, "news1.1", start="1")
        self.bundle("part2", *one, "news1.2", start="part")
        self.bundle("partbad", "ui1", "core1", "radio1.1", "news1.1", start="1")
        self.bundle("partless", "ui1", "core1", "news1", start="1", gone=["ivx-plugin-radio"])
        self.bundle("partmore", *one, "news1", "lib1", start="1")
        self.bundle("libs", *one, "news1", "lib1", "lib2")
        self.bundle("nolib", *one, "news1", "lib2", start="libs", gone=["lib1"])
        self.bundle("libswant", *one, "news1", "lib1", "wants")
        self.bundle("nolibwant", *one, "news1", "wants", start="libswant", gone=["lib1"])
        self.bundle("qt12", *one, "news1", "qt6.12.0", "view1")
        self.bundle("qt13", *one, "news1", "qt6.13.0", "view2", start="qt12")
        self.bundle("qt13alone", *one, "news1", "qt6.13.0", "view1", start="qt12")
        self.bundle("withqt", *one, "news1", "qt6.13.0")
        self.bundle("corescope2", "ui2", "corescope", "radio2", "news2", "set2")
        self.bundle("othertheia", "ui2", "core2", "radio2", "news2", theia="0.4.0")
        two = ("ui2", "core2", "radio2", "news2")
        self.bundle("conf", *two, "cfgemu1")
        self.bundle("confonly", *two, "cfgemu2", start="conf")
        for k in ("pi4", "badzone", "other", "script", "program", "outside", "link"):
            self.bundle("conf" + k, *two, "cfg" + k)
        self.bundle("confothergone", *two, "cfgother", start="conf", gone=["ivx-config-emu"])

    def bundle(self, name, *parts, theia="0.3.3", qt="6.12.0", start=None, gone=()):
        """start: a partial one, from that bundle; what it is as a whole is kept beside it, for a car to have and for the next to start from."""
        if start:
            whole = self.bundle(name + "-whole", *parts, theia=theia)
            (whole / "bundle").write_text((whole / "bundle").read_text().replace("-whole", ""))
            start = self.bundles.get(start + "-whole") or self.bundles[start]
        d = self.bundles[name] = self.out / "bundles" / name
        d.mkdir(parents=True)
        for p in parts:
            shutil.copy(self.rpm[p], d)
        subprocess.run([str(LIST), "b" + name, theia, qt, str(d), *([str(start), *gone] if start else [])], check=True, stderr=subprocess.DEVNULL)
        return d


class Car:
    """The part of a car that the module sees, as an image with bundle 1 leaves it."""

    def __init__(self, shop, module, at, own_bundle=True):
        self.shop, self.at, self.said = shop, at, ""
        for d in ("libexec/ivx", "share-ivx/plugins", "theia/tree.d", "system", "var/play", "var/lib/ivx/bundles", "var/lib/ivx/plugins",
                  "var/lib/ivx-plugin-state/radio", "var/root", "bin", "etc/vehicle", "kuksa"):
            (at / d).mkdir(parents=True)
        for name, text in {**PLAYED, "ivx-bundle": module}.items():
            (at / "bin" / name).write_text(text)
            (at / "bin" / name).chmod(0o755)
        (at / "var/lib/ivx-plugin-state/radio/station").write_text("one\n")
        (at / "var/play/car").write_text("PARKED\n")
        (at / "group").write_text("root:x:0:\ntheia:x:0:\n")
        (at / "share-ivx/vehicle-domains").write_text(DOMAINS)
        shutil.copy(shop.out / "key", at / "kuksa/jwt.key")
        (at / "var/lib/mender").mkdir(parents=True)
        (at / "var/lib/mender/device_type").write_text("device_type=ivx-emu\n")
        (at / "libexec/ivx/ivx-target-apply").write_text(APPLY)
        (at / "libexec/ivx/ivx-target-apply").chmod(0o755)
        self.sh("rpm -U --nodeps /shop/rpms/noarch/theia-runtime-0.3.3-r0.noarch.rpm /shop/rpms/noarch/qtbase-6.12.0-r0.noarch.rpm /shop/bundles/1/*.rpm")
        self.sh("systemctl restart ivx-system-ui.service nina-car-core.service")
        assert self.has() == all_of("1"), "the played car was not made: " + self.said
        (at / "etc/vehicle/news.scope").unlink()          # as the image's build leaves it
        self.token("news", RIGHTS.removeprefix("group:theia "))
        if own_bundle:
            self.sh("cp -r /shop/bundles/1 /var/lib/ivx/bundles/b1; printf 'current b1\\nformer -\\n' > /var/lib/ivx/bundles/state")
        self.said = ""

    def sh(self, command):
        a = self.at
        r = subprocess.run(["bwrap", "--unshare-all", "--die-with-parent", "--uid", "0", "--gid", "0", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                            "--ro-bind", "/usr/bin", "/usr/bin", "--ro-bind", "/usr/sbin", "/usr/sbin", "--ro-bind", "/usr/lib/rpm", "/usr/lib/rpm",
                            "--ro-bind", "/usr/lib/x86_64-linux-gnu", "/usr/lib/x86_64-linux-gnu", "--ro-bind", "/usr/lib64", "/usr/lib64",
                            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                            "--symlink", "usr/sbin", "/sbin", "--ro-bind", "/etc/alternatives", "/etc/alternatives",
                            "--bind", f"{a}/libexec", "/usr/libexec", "--bind", f"{a}/share-ivx", "/usr/share/ivx", "--bind", f"{a}/theia", "/usr/lib/theia",
                            "--bind", f"{a}/system", "/usr/lib/systemd/system", "--bind", f"{a}/var", "/var", "--bind", f"{a}/etc", "/etc/ivx", "--ro-bind", f"{a}/kuksa", "/etc/kuksa-val", "--ro-bind", f"{a}/group", "/etc/group", "--ro-bind", str(self.shop.out), "/shop",
                            "--ro-bind", f"{a}/bin", "/car", "--ro-bind", str(FILES), "/files", "--clearenv", "--setenv", "PATH", "/car:/usr/bin:/usr/sbin", "--setenv", "HOME", "/var/root",
                            "--setenv", "IVX_BUNDLE_WAIT_S", str(getattr(self, "wait", 2)), "--setenv", "IVX_BUNDLE_STABLE_S", "0", "--setenv", "IVX_BUNDLE_PARKED_S", "3", "sh", "-c", command],
                           capture_output=True, text=True, timeout=60)
        self.said += f"$ {command}\n{r.stdout}{''.join(x + chr(10) for x in r.stderr.splitlines() if 'Alien' not in x and 'you know what' not in x)}-> {r.returncode}\n"
        return r

    def module(self, state):
        return self.sh(f"ivx-bundle {state} /var/work").returncode

    def mender(self, bundle, cut=None, commit=True):
        """What Mender does with a deployment. cut: the name of the place where the power goes. True: installed and committed."""
        self.sh(f"rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/{bundle} /var/work/files")
        return self.go_on(cut, commit)

    def go_on(self, cut=None, commit=True):
        if cut:
            self.sh(f"touch /var/play/cut-{cut}")
        code = self.module("ArtifactInstall")
        if cut:
            assert not (self.at / f"var/play/cut-{cut}").exists(), "the power did not go: that place was not passed"
            return None
        if code == 0 and commit:
            code = self.module("ArtifactCommit")
        self.rolled = self.module("ArtifactRollback") if code else 0
        if code or commit:
            self.module("Cleanup")
        return code == 0

    def starts(self):
        """The car is switched on after a cut: the unit first, then Mender, which takes back what it did not see end."""
        code = self.module("resume")
        half = self.has()
        self.rolled = self.module("ArtifactRollback")
        self.module("Cleanup")
        return code, half

    def has(self):
        """What rpm and the disk say, which must be the same: {package: version}"""
        out = {}
        for line in self.sh("rpm -qa --qf '%{NAME} %{VERSION}\\n' | sort; rpm -Va >&2; true").stdout.splitlines():
            name, version = line.split()
            assert name not in out, f"{name} is there twice"
            out[name] = version
        programs = {n for n in out if not n.startswith("ivx-config-")}       # a configuration has no program
        for name in programs:
            assert (self.at / "libexec/ivx" / name).read_text().split()[0] == out[name], f"{name}: rpm says {out[name]}, the disk not"
        assert {f.name for f in (self.at / "libexec/ivx").iterdir()} - {"ivx-target-apply"} == programs, "a file that no package has"
        return {k.removeprefix("ivx-plugin-"): v for k, v in out.items() if k not in ("theia-runtime", "qtbase")}

    def state(self):
        d = self.at / "var/lib/ivx/bundles"
        return ((d / "state").read_text().split()[1::2] if (d / "state").exists() else None, (d / "mark").exists(), sorted(x.name for x in d.iterdir() if x.is_dir()))

    def token(self, name, scopes, iat=1):
        """A token as the image's build makes it, but for its signature."""
        claims = base64.urlsafe_b64encode(json.dumps({"sub": name, "iat": iat, "scope": scopes, "?": "~~~"}, separators=(",", ":")).encode()).rstrip(b"=")
        (self.at / f"etc/vehicle/{name}.token").write_bytes(b"x." + claims + b".x")

    def rights(self):
        """{name: scopes} of all tokens; each that is not the image's is held against the car's public key."""
        out = {}
        for f in (self.at / "etc/vehicle").iterdir():
            assert f.suffix == ".token", f.name + " is left there"
            body, signature = f.read_bytes().rsplit(b".", 1)
            head, claims = (json.loads(base64.urlsafe_b64decode(x + b"==")) if x != b"x" else None for x in body.split(b"."))
            out[f.stem] = claims["scope"]
            if not head:
                continue
            (self.at / "var/s").write_bytes(base64.urlsafe_b64decode(signature + b"=="))
            assert subprocess.run(["openssl", "dgst", "-sha256", "-verify", self.shop.out / "public", "-signature", self.at / "var/s"], input=body, capture_output=True).returncode == 0
            assert head == {"alg": "RS256", "typ": "JWT"} and claims["sub"] == f.stem and claims["aud"] == ["kuksa.val"] and claims["exp"] - claims["iat"] == 15 * 31556952
            assert f.stat().st_mode & 0o777 == (0o600 if f.stem == "core" or "Newspaper" in claims["scope"] else 0o640), oct(f.stat().st_mode)    # these two name no group
        return out

    def station(self, text=None):
        f = self.at / "var/lib/ivx-plugin-state/radio/station"
        if text:
            f.write_text(text + "\n")
        return f.read_text().strip()


def all_of(v, *more):
    return {k: v for k in ("ivx-system-ui", "nina-car-core", "radio", "news", *more)}


ONE = (["b1", "-"], False, ["b1"])
FIRST = {"news": "read:Vehicle.Speed actuate:Vehicle.Cabin.News.A"}       # as the image wrote it
MADE = {"news": "actuate:Vehicle.Cabin.News.A read:Vehicle.Speed"}        # as the car does


def untouched(car):
    assert car.has() == all_of("1") and car.state() == ONE, (car.has(), car.state())
    assert car.rights() == FIRST, car.rights()
    assert not (car.at / "var/play/tree").exists(), "something was started anew"


# ---- the cases ----------------------------------------------------------------------

def good(car):
    """a good bundle, then a further one, then back to an older one"""
    assert car.mender("2") and car.has() == all_of("2") and car.state() == (["b2", "b1"], False, ["b1", "b2"]), car.state()
    assert "--check ivx-plugin-radio" in (car.at / "var/play/tree").read_text()
    assert car.mender("more") and car.has() == all_of("2", "maps") and car.state() == (["bmore", "b2"], False, ["b2", "bmore"]), car.state()
    assert car.station() == "one"


def bare(car):
    """a car that has the shell alone gets her and the plugins, with their rights and folders; a bad one leaves it as bare as it was"""
    car.sh("rpm -e ivx-plugin-radio ivx-plugin-news nina-car-core; cd /var/lib/ivx/bundles; rm -rf b1 /var/lib/ivx-plugin-state /etc/ivx/vehicle/*; "
           "cp -r /shop/bundles/bare bbare; printf 'current bbare\\nformer -\\n' > state")
    kept, own = car.at / "var/lib/ivx-plugin-state/maps", {"ivx-system-ui": "1"}
    assert car.has() == own and not kept.exists()
    assert not car.mender("3") and car.has() == own and car.rights() == {} and car.state() == (["bbare", "-"], False, ["bbare"]), car.state()
    assert car.mender("more") and car.has() == all_of("2", "maps") and car.rights() == MADE and kept.is_dir(), car.rights()
    assert car.state() == (["bmore", "bbare"], False, ["bbare", "bmore"]), car.state()


def empty(car):
    """Everything of the application goes, and the car says that it has nothing; nobody says that it is parked."""
    car.sh("rpm -e ivx-plugin-radio ivx-plugin-news nina-car-core ivx-system-ui; cd /var/lib/ivx/bundles; rm -rf b1 /var/lib/ivx-plugin-state /etc/ivx/vehicle; "
           "printf 'current nothing\\nformer -\\n' > state; echo RUNNING > /var/play/car")
    assert car.has() == {}


NOTHING = (["nothing", "-"], False, [])


def is_empty(car):
    kept = car.at / "var/lib/ivx-plugin-state"
    left = [*(car.at / "etc").glob("vehicle/*")] + ([*kept.iterdir()] if kept.exists() else [])
    assert car.has() == {} and car.state() == NOTHING and not left, (car.has(), car.state(), left)


def nothing(car):
    """a car with nothing: a good bundle gives it all, then a further one; one that is not good leaves it with nothing"""
    empty(car)
    assert not car.mender("3") and car.rolled == 0, "a plugin that does not run"
    is_empty(car)
    assert car.mender("more") and car.has() == all_of("2", "maps") and car.rights() == MADE and car.state() == (["bmore", "nothing"], False, ["bmore"]), car.state()
    (car.at / "var/play/car").write_text("RUNNING\n")
    assert not car.mender("2") and "not now" in car.said, "a car that has something must be known to be parked"
    (car.at / "var/play/car").write_text("PARKED\n")
    assert car.mender("2") and car.has() == all_of("2") and car.state()[0] == ["b2", "bmore"]


def nothing_after_commit(car):
    """Mender takes the first bundle back after it was committed: nothing again"""
    empty(car)
    assert car.mender("2") and car.module("ArtifactRollback") == 0
    car.module("Cleanup")
    is_empty(car)


def nothing_driving(car):
    """a car with nothing that is known to drive: nothing begins"""
    empty(car)
    (car.at / "var/play/car").write_text("DRIVING\n")
    assert not car.mender("2")
    is_empty(car)


def nothing_but(car):
    """it says that it has nothing, and has the shell: refused, for that could not be laid again"""
    empty(car)
    car.sh("rpm -U /shop/bundles/bare/*.rpm")
    assert not car.mender("2") and "beside it the car has ivx-system-ui" in car.said and car.has() == {"ivx-system-ui": "1"}


def nothing_rights(car):
    """the first bundle gives a program that is no plugin what the image gives it elsewhere; a plugin has its fence there too"""
    empty(car)
    assert not car.mender("others") and "not its own" in car.said
    is_empty(car)
    assert car.mender("corescope") and car.rights()["core"] == "actuate:Vehicle.Cabin.News.A"


def nothing_cut(place):
    def case(car):
        empty(car)
        assert car.mender("more", cut=place) is None
        code, half = car.starts()
        assert code == 0 and half == {} and car.rolled == 0
        is_empty(car)
        assert car.mender("more") and car.has() == all_of("2", "maps")
    case.__doc__ = f"a car with nothing, the power goes at {place}: nothing again, and the next one goes in"
    return case


def sync_script(car):
    """what Mender runs before it asks: a car with nothing asks though nobody says parked; one that has something does not"""
    ask = lambda: car.sh("sh /files/Sync_Enter_10_parked").returncode  # noqa: E731
    play = car.at / "var/play/car"
    play.write_text("RUNNING\n")
    assert ask() == 21
    play.write_text("PARKED\n")
    assert ask() == 0
    empty(car)
    assert ask() == 0
    play.write_text("DRIVING\n")
    assert ask() == 21


class Station:
    """What the ground station keeps (scripts/ivx-bundle-fits), and its answer for a car."""

    def __init__(self, car, kept):
        self.car, self.at = car, car.at / "var/root/states"
        base = self.at / "base/image"
        base.mkdir(parents=True)
        shutil.copy(next((car.at / "var").rglob("rpmdb.sqlite")), base)        # of a car with nothing
        shutil.copy(car.at / "group", base)
        (base / "domains").write_text(DOMAINS)
        for k in kept:
            d = self.at / "bundles" / ("b" + k)
            shutil.copytree(car.shop.bundles.get(k + "-whole") or car.shop.bundles[k], d)
            shutil.copy(car.shop.bundles[k] / "bundle", d)

    def says(self, k, other_list=False, **reported):
        sent = (self.car.shop.bundles[k] / "bundle").read_bytes() + b"x" * other_list
        device = dict(x.split("=", 1) for x in self.car.sh("ivx-bundle report").stdout.splitlines() if "=" in x)
        device = device | dict([(self.car.at / "var/lib/mender/device_type").read_text().strip().split("=")]) | reported      # Mender's own attribute
        r = subprocess.run([sys.executable, HERE.parents[1] / "scripts/ivx-bundle-fits"], capture_output=True, text=True, env={**os.environ, "IVX_STATES": str(self.at), "IVX_BUNDLE_MODULE": str(self.car.at / "bin/ivx-bundle")},
                           input=json.dumps({"artifact": {"name": "b" + k, "updates": [{"files": [{"name": "bundle", "checksum": hashlib.sha256(sent).hexdigest()}]}]}, "device": device}))
        self.car.said += f"station, {k}: {r.returncode} {r.stdout}{r.stderr}\n"
        return r.returncode, r.stdout.strip()


def station(car):
    """the ground station says of each bundle what the car itself says, from what the car reports: with nothing, and with a bundle"""
    empty(car)
    s = Station(car, ("1", "2", "part", "part2", "mixed", "wider", "others", "alone", "corescope", "corescope2", "othertheia"))

    def both(k, word=""):
        code, why = s.says(k)
        car.sh(f"rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/{k} /var/work/files")
        own = car.sh("ivx-bundle check /var/work")
        car.module("Cleanup")
        assert (code == 0) == (own.returncode == 0) == (not word) and code < 2, (k, code, why, own.stderr)
        assert word in why and word in own.stderr, (k, why, own.stderr)
    both("1")
    both("part", "it starts from b1, this car has nothing")
    both("mixed", "is needed by")
    both("others", "not its own")
    both("othertheia", "built for theia 0.4.0")
    assert car.mender("corescope")
    (car.at / "var/play/car").write_text("PARKED\n")
    both("corescope2")                          # what the first one gave her core it keeps
    assert car.mender("1")
    for k, word in (("part", ""), ("part2", "it starts from bpart, this car has b1"), ("2", ""), ("mixed", "is needed by"), ("alone", "no new version of nina-car-core"), ("wider", ""), ("others", "not its own"), ("1", "is what runs")):
        both(k, word)
    assert car.has() == all_of("1") and car.state()[0] == ["b1", "bcorescope"], "a look changed something"


def station_not_known(car):
    """what the station cannot know it does not send: another list, a car that says nothing, another image, another package"""
    empty(car)
    s = Station(car, ("1", "2", "part"))
    assert car.mender("1") and s.says("part") == (0, "") and s.says("part", other_list=True)[1] == "bpart on Mender's server is not the one that the station has"
    assert "does not have the packages of bmixed" in s.says("mixed")[1] and "has not reported" in s.says("part", ivx_bundle="")[1]
    assert "not those of the station's b1" in s.says("part", ivx_bundle_digest="0" * 64)[1]
    car.sh("rpm -U /shop/rpms/noarch/ivx-plugin-news-1.1-r0.noarch.rpm")
    assert "not those of its bundle b1" in s.says("part")[1]
    car.sh("rpm -U --oldpackage /shop/rpms/noarch/ivx-plugin-news-1-r0.noarch.rpm /shop/rpms/noarch/lib1-1-r0.noarch.rpm")
    code, why = s.says("part")
    assert code == 1 and "no image with these packages" in why, why


def station_config(car):
    """bundles with a configuration: the station counts it as the car does, and knows the car's kind from its inventory"""
    empty(car)
    s = Station(car, ("conf", "confonly", "confpi4"))
    assert s.says("conf") == (0, ""), car.said
    code, why = s.says("confpi4")
    assert code == 1 and "is for ivx-pi4, this unit is ivx-emu" in why, why
    code, why = s.says("conf", device_type="")
    assert code == 1 and "its kind is not known" in why, why
    assert car.mender("conf"), car.said
    assert s.says("confonly") == (0, ""), car.said
    code, why = s.says("confpi4")
    assert code == 1 and "ivx-config-emu" in why + car.said, why


def older(car):
    """a deployment may put an older one in its place"""
    assert car.mender("2") and car.mender("1") and car.has() == all_of("1") and car.state()[0] == ["b1", "b2"]


def lacks(car):
    """a plugin of the car that the bundle does not have: gone, with nothing said, and there again when one has it; what it kept stays"""
    assert car.mender("less") and car.station() == "one"
    has = all_of("2")
    del has["radio"]
    assert car.has() == has and car.state() == (["bless", "b1"], False, ["b1", "bless"]), car.has()
    assert not (car.at / "var/lib/ivx/bundles/off").exists()
    assert car.mender("2") and car.has() == all_of("2")


def lacks_back(car):
    """back from a bundle that lacks one: it is there again"""
    assert not car.mender("lessbad") and car.rolled == 0 and car.has() == all_of("1") and car.state() == ONE


def not_parked(car):
    """ready, driving, no answer: nothing is touched"""
    for how in ("READY", "DRIVING", "nobody answers"):
        (car.at / "var/play/car").write_text(how + "\n")
        assert not car.mender("2") and "not now" in car.said, how
        untouched(car)


def parked_later(car):
    """it waits until the car is parked"""
    (car.at / "var/play/car").write_text("later\n")
    assert car.mender("2") and car.has() == all_of("2")


def alone(car):
    """the shell without her core: that is no plugin"""
    assert not car.mender("alone") and "no new version of nina-car-core" in car.said
    untouched(car)


def persons(car):
    """a plugin that a person installed: back with the former bundle, and gone when the new one is good"""
    d = car.at / "var/lib/ivx/plugins"
    (d / "chess").mkdir()
    (d / "chess/plugin.yaml").write_text("name: chess\n")
    assert not car.mender("3") and car.rolled == 0 and [x.name for x in d.iterdir()] == ["chess"] and (d / "chess/plugin.yaml").exists(), car.said
    assert car.mender("2", commit=False) and not (d / "chess").exists() and (d / ".off/chess/plugin.yaml").exists()
    assert car.module("ArtifactCommit") == 0 and car.module("Cleanup") == 0 and not list(d.iterdir())


def persons_cut(car):
    """the power goes after a person's plugin was put aside: it is back"""
    d = car.at / "var/lib/ivx/plugins"
    (d / "chess").mkdir()
    car.mender("2", cut="start")
    assert not (d / "chess").exists()
    car.starts()
    assert (d / "chess").exists() and car.has() == all_of("1")


def stray(car):
    """a plugin's folder that no package has"""
    (car.at / "share-ivx/plugins/chess").mkdir()
    assert not car.mender("2") and "chess,-of-no-package" in car.said
    untouched(car)


def mixed(car):
    """a plugin of another build among them"""
    assert not car.mender("mixed") and "do not go together" in car.said
    untouched(car)


def theia(car):
    """for another Theia"""
    assert not car.mender("othertheia") and "built for theia 0.4.0, this car has 0.3.3" in car.said
    untouched(car)


def once(car):
    """each unit starts once, when all is laid, though the packages' scripts want it too; what waits for a file does, and the sound server reads its settings"""
    n = lambda: int((car.at / "var/play/ivx-system-ui.service").read_text())  # noqa: E731
    was = n()
    assert car.mender("2") and n() == was + 1 and not (car.at / "var/play/begun").exists(), (was, n())
    assert car.mender("more") and n() == was + 2
    assert (car.at / "var/play/begun").read_text().splitlines() == ["try-restart pipewire.service", "udev control", "udev trigger", "udev settle", "start maps.path"]


def laid(car):
    """When each program was laid: another number when it was laid again, though it be the same."""
    return {f.name: (f.stat().st_ino, f.stat().st_ctime_ns) for f in (car.at / "libexec/ivx").iterdir()}


def on(car, bundle):
    """The car has this bundle instead of its first."""
    car.sh(f"rpm -U --oldpackage --replacepkgs --nodeps /shop/bundles/{bundle}/*.rpm; rm -f /etc/ivx/vehicle/*.scope; cd /var/lib/ivx/bundles; rm -rf b1; "
           f"cp -r /shop/bundles/{bundle} b{bundle}; printf 'current b{bundle}\\nformer -\\n' > state")
    return car.has(), laid(car)


def changed(car, before):
    now = laid(car)
    return {k.removeprefix("ivx-plugin-") for k in before.keys() | now.keys() if before.get(k) != now.get(k)}


def partial(car):
    """only what changed is brought and laid, the car's bundle is whole all the same; back, on, a further one, a whole one"""
    assert sorted(x.name for x in car.shop.bundles["part"].iterdir()) == ["bundle", "ivx-plugin-news.rpm"]
    own, before = car.has(), laid(car)
    assert car.mender("part") and car.has() == own | {"news": "1.1"} and changed(car, before) == {"news"}, changed(car, before)
    assert "1 of its 4 packages" in car.said and car.rights() == MADE and car.state() == (["bpart", "b1"], False, ["b1", "bpart"])
    at = car.at / "var/lib/ivx/bundles"
    assert len(list((at / "bpart").glob("*.rpm"))) == 4 and (at / "bpart/ivx-system-ui.rpm").stat().st_ino == (at / "b1/ivx-system-ui.rpm").stat().st_ino
    assert car.module("ArtifactRollback") == 0 and car.has() == own and changed(car, before) == {"news"} and car.rights() == MADE
    car.module("Cleanup")
    assert car.state() == ONE and car.mender("part") and car.mender("part2") and car.has() == own | {"news": "1.2"} and changed(car, before) == {"news"}
    assert "News.B" in car.rights()["news"] and car.mender("2") and car.has() == all_of("2")


def partial_bad(car):
    """a partial one that does not run: the former packages again, and no other is laid"""
    before = laid(car)
    assert not car.mender("partbad") and car.rolled == 0 and car.has() == all_of("1") and car.state() == ONE and changed(car, before) == {"radio", "news"}


def partial_elsewhere(car):
    """a car with another bundle, with another package than its bundle says, with nothing: refused, by name"""
    assert not car.mender("part2") and "it starts from bpart, this car has b1" in car.said
    untouched(car)
    car.sh("rpm -U /shop/rpms/noarch/ivx-plugin-news-1.1-r0.noarch.rpm")
    assert not car.mender("part") and "this car has another ivx-plugin-news" in car.said and car.has()["news"] == "1.1"
    assert car.mender("1") is False and car.mender("2") and car.has() == all_of("2"), "a whole one mends such a car"
    empty(car)
    car.sh("rm -rf /var/lib/ivx/bundles/b*")
    assert not car.mender("part") and "this car has nothing" in car.said
    is_empty(car)


def partial_torn(car):
    """a partial one that lacks a package which changed"""
    car.sh("rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/part /var/work/files; rm /var/work/files/*.rpm")
    assert not car.go_on() and "it has no ivx-plugin-news" in car.said
    untouched(car)


def partial_less(car):
    """nothing comes and a plugin goes; and it is there again on the way back"""
    before = laid(car)
    assert car.mender("partless") and changed(car, before) == {"radio"} and "radio" not in car.has() and car.module("ArtifactRollback") == 0
    assert car.has() == all_of("1") and changed(car, before) == {"radio"}


def partial_cut(place):
    def case(car):
        before = laid(car)
        assert car.mender("part", cut=place) is None
        code, half = car.starts()
        assert code == 0 and half == all_of("1") and car.rolled == 0 and car.state() == ONE and changed(car, before) <= {"news"}
        assert car.mender("part") and car.has() == all_of("1") | {"news": "1.1"}
    case.__doc__ = f"a partial one, the power goes at {place}: the former packages again, and then it goes in"
    return case


def library_goes(car):
    """a library that nobody needs any more: only when the list says so; not while something needs it"""
    own, before = on(car, "libs")
    car.sh("rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/nolib /var/work/files; sed -i /^gone/d /var/work/files/bundle")
    assert not car.go_on() and "no new version of lib1" in car.said and car.has() == own
    assert car.mender("nolib") and changed(car, before) == {"lib1"} and "lib1" not in car.has()


def library_needed(car):
    """a library that goes while a program that stays needs it: refused"""
    own, _ = on(car, "libswant")
    assert not car.mender("nolibwant") and "lib1 is needed by (installed) ivx-wants" in car.said and car.has() == own


def beside(car):
    """a package that the car has and that its bundle does not name: refused, for the way back would take it out"""
    assert not car.mender("withqt") and "beside it the car has qtbase" in car.said
    untouched(car)


def qt(car):
    """another Qt comes with all that was built with it, or not at all; and goes with them"""
    own, before = on(car, "qt12")
    assert not car.mender("qt13alone") and "built with the former Qt, and no new one of them comes: ivx-view" in car.said and car.has() == own
    assert car.mender("qt13") and changed(car, before) == {"qtbase", "ivx-view"} and (car.at / "libexec/ivx/qtbase").read_text().startswith("6.13.0")
    assert car.module("ArtifactRollback") == 0 and car.has() == own and (car.at / "libexec/ivx/qtbase").read_text().startswith("6.12.0")


def damaged(car):
    """a package that is damaged; one that rpm takes and that is not the listed one; a file more; a list with a path in it"""
    for how in ("sed -i -E '/plugin-news/s/[0-9a-f]{64}/'$(printf %064d 0)/ files/bundle", "printf x >> files/ivx-plugin-news*", "touch files/more.rpm", "sed -i 's, ivx-plugin-news.rpm, ../ivx-plugin-news.rpm,' files/bundle"):
        car.sh("rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/2 /var/work/files; cd /var/work; " + how)
        assert not car.go_on() and "not whole" in car.said, how
        untouched(car)
        car.said = ""


def rights(car):
    """a plugin's new version asks for more of what is its own: it has it, by nobody's leave; the former one has what it had"""
    assert car.mender("wider"), car.said
    assert car.rights() == {"news": "actuate:Vehicle.Cabin.News.A actuate:Vehicle.Cabin.News.B read:Vehicle.Cabin.* read:Vehicle.Speed"}, car.rights()
    assert car.mender("2") and car.rights() == MADE, car.rights()


def rights_back(car):
    """the way back gives the former rights again"""
    assert car.mender("wider") and car.module("ArtifactRollback") == 0 and car.has() == all_of("1") and car.rights() == MADE, car.rights()


def rights_gone(car):
    """a plugin that is gone has no token; on the way back it has it again"""
    assert car.mender("nonews") and car.rights() == {} and car.module("ArtifactRollback") == 0 and car.rights() == MADE, car.rights()


def not_its_own(car):
    """what another sets, what nobody sets, what is another's alone to read, by a wide word too; to provide; words that are none: refused"""
    for how in WRONG:
        car.said = ""
        assert not car.mender(how) and "refused: rights" in car.said and "news: " in car.said, (how, car.said)
        untouched(car)


def set_package(car):
    """what a plugin may set, in a package of its own that asks for the plugin: it is the plugin's, and goes with it"""
    assert not car.mender("strayset") and "radio-set: actuate" in car.said
    assert car.mender("set") and car.rights() == MADE | {"radio-set": "actuate:Vehicle.Cabin.Radio.A"}, car.said
    assert car.mender("less") and car.rights() == MADE, car.said


def new_domain(car):
    """a domain that the car's ledger does not have comes with the bundle, and goes with it"""
    assert not car.mender("nobodys") and car.mender("domains") and car.rights() == {"news": "actuate:Vehicle.Cabin.Newspaper"}, car.said
    assert car.module("ArtifactRollback") == 0 and car.rights() == MADE and not car.mender("nobodys")


def no_plugin(car):
    """her core asks to set a plugin's signal: refused; what the image gave it, it keeps"""
    assert not car.mender("corescope") and "core: actuate:Vehicle.Cabin.News.A" in car.said
    untouched(car)
    car.token("core", "actuate:Vehicle.Cabin.News.A")       # a token of that name, and this package never had it
    assert not car.mender("corescope")
    car.sh("rpm -U /shop/bundles/corescope/nina-car-core.rpm")                # an image that had it
    (car.at / "etc/vehicle/core.scope").unlink()
    assert car.mender("corescope") and car.rights() == MADE | {"core": "actuate:Vehicle.Cabin.News.A"}, car.said


def no_key(car):
    """a car whose image threw the key away: as much or less goes in with the tokens that it has, more is refused"""
    (car.at / "kuksa/jwt.key").unlink()
    assert not car.mender("wider") and "without the key" in car.said
    untouched(car)
    assert car.mender("2")
    (car.at / "etc/vehicle/news.scope").unlink()            # the list stays there beside its token: nothing reads it
    assert car.rights() == FIRST


def wrong_clock(car):
    """a car that does not know the time yet: a token ends 15 years after the last one that it has, not after 1970"""
    car.token("news", RIGHTS.removeprefix("group:theia "), 2500000000)
    assert car.mender("2")
    claims = json.loads(base64.urlsafe_b64decode((car.at / "etc/vehicle/news.token").read_bytes().split(b".")[1] + b"=="))
    assert claims["iat"] == 2500000000, claims


def no_way_back(car):
    """an image that laid no bundle of its own"""
    car.sh("rm -rf /var/lib/ivx/bundles/*")
    assert not car.mender("2") and "no bundle of its own" in car.said and car.has() == all_of("1")


def spoiled_way_back(car):
    """the car's own bundle is damaged: seen before, not when it is needed"""
    car.sh("printf x >> $(ls /var/lib/ivx/bundles/b1/ivx-plugin-news*)")
    assert not car.mender("2") and "no bundle of its own" in car.said and car.has() == all_of("1")


def does_not_run(car):
    """a plugin that dies, a shell without Home, a core that starts again and again, one that is not there: back, by its name"""
    for v, name in (("3", "ivx-plugin-radio"), ("4", "ivx-system-ui.service"), ("5", "started-again"), ("6", "nina-car-core.service")):
        car.said = ""
        assert not car.mender(v) and "does not run:" in car.said and name in car.said.split("does not run:")[1].split("\n")[0], (v, car.said)
        assert car.rolled == 0 and car.has() == all_of("1") and car.state() == ONE, (v, car.has(), car.state())


def keeps_falling(car):
    """a plugin that Theia starts again and again is named so; one that never comes up is not"""
    car.said = ""
    assert not car.mender("falls") and car.has() == all_of("1"), car.said
    assert "does not run:" in car.said, car.said[-3000:]
    line = car.said.split("does not run:")[1].split("\n")[0]
    assert "ivx-plugin-radio (keeps falling)" in line, car.said
    car.said = ""
    assert not car.mender("3") and "ivx-plugin-radio" in car.said.split("does not run:")[1].split("\n")[0] and "keeps falling" not in car.said, car.said


def slow(car):
    """a slow car: the groups alone take longer than all the time there is for the units, and the shell is up a while after: it is good"""
    assert car.mender("7") and car.has() == all_of("7") and "it took:" in car.said


def broken(car):
    """a unit that systemd starts again and again, one that it gave up: back at once, not when the time is over"""
    for v, why in (("8", "nina-car-core.service (starts again and again)"), ("9", "nina-car-core.service (failed)")):
        car.said = ""
        assert not car.mender(v) and why in car.said and "not up after" not in car.said, (v, car.said)
        assert car.rolled == 0 and car.has() == all_of("1") and car.state() == ONE, (v, car.has(), car.state())


def apart(car):
    """the groups of Theia's tree are started anew one after the other: a supervisor that is asked for all at once takes its services for dead"""
    asked = car.at / "var/asked"
    asked.write_text("")
    assert car.mender("2")
    lines = asked.read_text().splitlines()
    at = [int(line.split()[0]) for line in lines if line != "list"]
    assert lines[1::2] == ["list"] * len(at), f"the next one is asked for before the supervisor answers again: {lines}"
    assert len(at) > 1 and all(b - a > 0.18e9 for a, b in zip(at, at[1:])), asked.read_text()


def gives_up(car):
    """the supervisor ends itself while the groups are started anew and is there again later: a good bundle is looked at once more and stays"""
    car.wait = 10                                           # the supervisor away several times: on a busy build machine 2 s are too few
    away = car.at / "var/play/gives-up"
    away.write_text("")
    assert car.mender("2"), car.said
    assert "looked at once more:" in car.said and not away.exists() and car.has() == all_of("2")
    away.write_text("")                                     # it gives up once more while the first group is looked at again
    (car.at / "var/play/away-again").write_text("")
    car.said = ""
    assert car.mender("1"), car.said
    assert "looked at once more:" in car.said and not (car.at / "var/play/away-again").exists() and car.has() == all_of("1")
    (car.at / "var/play/away-first").write_text("")        # it is starting anew when the folder is read again
    car.said = ""
    assert car.mender("2"), car.said
    assert not (car.at / "var/play/away-first").exists() and car.has() == all_of("2")
    car.said = ""
    assert car.mender("1"), car.said
    away.write_text("")                                     # and a broken plugin does not get by with it
    car.said = ""
    assert not car.mender("3") and "ivx-plugin-radio" in car.said.split("does not run:")[1].split("\n")[0] and car.has() == all_of("1"), car.said


def new_plugin_back(car):
    """back from a bundle that brought a plugin more: it is gone again"""
    assert not car.mender("morebad") and car.rolled == 0 and car.has() == all_of("1") and car.state() == ONE, car.has()


def life_before(car):
    """a unit that was started again often before this install, and only takes a while now, is not broken"""
    car.sh("echo 40 > /var/play/ivx-system-ui.service")
    assert car.mender("7") and car.has() == all_of("7")


def kept(car):
    """what a plugin keeps goes back with it"""
    real = car.module

    def module(state):
        if state == "ArtifactRollback":
            car.station("a form that only the new one reads")
        return real(state)
    car.module = module
    assert not car.mender("3") and car.station() == "one", car.station()


def rolled_back_after_commit(car):
    """Mender takes a committed one back"""
    assert car.mender("2") and car.module("ArtifactRollback") == 0
    assert car.has() == all_of("1") and car.state()[:2] == (["b1", "-"], False), car.state()


def back_fails(car):
    """the former one does not run either: said, never hidden"""
    car.sh("rpm -U --oldpackage --nodeps --force /shop/bundles/6/nina*.rpm; rm -rf /var/lib/ivx/bundles/*; cp -r /shop/bundles/6 /var/lib/ivx/bundles/b6;"
           "printf 'current b6\\nformer -\\n' > /var/lib/ivx/bundles/state")
    assert not car.mender("3") and car.rolled == 1 and "back failed" in car.said and "a person is needed" in car.said


def cut(place):
    def case(car):
        assert car.mender("more" if place.endswith("maps-2") else "2", cut=place) is None
        assert car.state()[1], "no mark"
        code, then = car.starts()
        assert code == 0 and then == all_of("1"), (code, then)
        assert car.rolled == 0 and car.has() == all_of("1") and car.state() == ONE, (car.rolled, car.state())
        assert car.rights() in (FIRST, MADE), car.rights()
        assert car.mender("2") and car.has() == all_of("2") and car.rights() == MADE   # and the next one goes in
    case.__doc__ = f"the power goes at {place}"
    return case


def cut_twice(car):
    """the power goes again while the former one is laid"""
    car.mender("2", cut="nina-car-core-2")
    car.sh("touch /var/play/cut-ivx-system-ui-1")
    car.module("resume")
    assert car.state()[1] and not (car.at / "var/play/cut-ivx-system-ui-1").exists()
    code, then = car.starts()
    assert code == 0 and then == all_of("1") and car.rolled == 0 and car.state() == ONE


def cut_in_commit(car):
    """the power goes in the commit, after the state was written: it stays"""
    assert car.mender("2", commit=False)
    car.sh("printf 'current b2\\nformer b1\\n' > /var/lib/ivx/bundles/state")
    assert car.module("resume") == 0 and car.has() == all_of("2") and car.state()[:2] == (["b2", "b1"], False)


def zone(car):
    f = car.at / "etc/target.d/zone"
    return f.read_text().strip() if f.exists() else None


def config_good(car):
    """a bundle with its configuration: laid with it, and the unit tells which"""
    assert car.mender("conf"), car.said
    assert car.has() == all_of("2") | {"ivx-config-emu": "1"} and zone(car) == "Europe/Somewhere"
    car.said = ""
    car.sh("ivx-bundle report")
    assert "ivx_config=ivx-config-emu 1-r0" in car.said, car.said


def config_only(car):
    """a configuration changed, nothing else: one package is laid"""
    assert car.mender("conf"), car.said
    car.said = ""
    assert car.mender("confonly"), car.said
    assert "runs: 1 of its 5 packages were laid" in car.said and zone(car) == "Europe/Elsewhere", car.said


def config_kind(car):
    """a configuration for another kind of board: refused before anything is laid"""
    assert not car.mender("confpi4") and "is for ivx-pi4, this unit is ivx-emu" in car.said and car.has() == all_of("1") and zone(car) is None, car.said


def config_not_data(car):
    """a configuration with a script, a program, a file outside its places, a link out of them: each refused, nothing laid"""
    for b, why in (("confscript", "has a script"), ("confprogram", "(a program)"), ("confoutside", "/etc/ivx/elsewhere.conf"), ("conflink", "(a link to /etc/passwd)")):
        car.said = ""
        assert not car.mender(b) and why in car.said and car.has() == all_of("1") and zone(car) is None, b + ": " + car.said


def config_not_taken(car):
    """the applier says that a setting was not taken: back to the former bundle, its configuration again"""
    assert car.mender("conf"), car.said
    car.said = ""
    assert not car.mender("confbadzone") and "its-configuration" in car.said, car.said
    assert car.has() == all_of("2") | {"ivx-config-emu": "1"} and zone(car) == "Europe/Somewhere", car.said


def config_no_applier(car):
    """a configuration on a unit whose software has no applier: not good, back"""
    (car.at / "libexec/ivx/ivx-target-apply").unlink()
    assert not car.mender("conf") and "no applier" in car.said and car.has() == all_of("1"), car.said


def config_other_target(car):
    """another target only on purpose: without `gone` for the present one refused, with it laid"""
    assert car.mender("conf"), car.said
    car.said = ""
    assert not car.mender("confother") and "no new version of" in car.said and "ivx-config-emu" in car.said, car.said
    car.said = ""
    assert car.mender("confothergone"), car.said
    assert car.has() == all_of("2") | {"ivx-config-other": "1"}, car.said


CASES = {f.__name__: f for f in (keeps_falling, config_good, config_only, config_kind, config_not_data, config_not_taken, config_no_applier, config_other_target, good, apart, gives_up, bare, nothing, nothing_after_commit, nothing_driving, nothing_but, nothing_rights, sync_script, station, station_config, station_not_known, older, lacks, lacks_back, not_parked, once, partial, partial_bad, partial_elsewhere, partial_torn, partial_less, library_goes, library_needed, beside, parked_later, alone, persons, persons_cut, stray, mixed, theia, qt, rights, rights_back, rights_gone, not_its_own, set_package, new_domain, no_plugin, no_key, wrong_clock, damaged, no_way_back, spoiled_way_back, does_not_run, slow, broken, life_before, new_plugin_back,
                                 kept, rolled_back_after_commit, back_fails, cut_twice, cut_in_commit)}
CASES |= {"cut_" + p.replace("-", "_"): cut(p) for p in ("ivx-system-ui-2", "nina-car-core-2", "ivx-plugin-news-2", "ivx-plugin-maps-2", "start")}
CASES |= {"partial_cut_" + p.replace("-", "_").replace(".", "_"): partial_cut(p) for p in ("ivx-plugin-news-1.1", "start")}
CASES |= {"nothing_cut_" + p.replace("-", "_"): nothing_cut(p) for p in ("ivx-system-ui-2", "ivx-plugin-maps-2", "start")}

# Each rule taken away: (what is replaced, by what, the case that must see it)
CONTROLS = [
    ('*"without a restart"* | *"was started again"*) bad="$bad $g (keeps falling)" ;;', '*"never so"*) ;;', "keeps_falling"),
    ('    config_fits "$NEW" || no "refused: its configuration is not for this unit"\n', "", "config_kind"),
    ('    [ "$kind" = "$mine" ] ||', "    true ||", "config_kind"),
    ('[ -z "$(rpm -qp --scripts --triggers --filetriggers "$cfile" 2>/dev/null)" ] ||', "true ||", "config_not_data"),
    ('            -*[xsStT]*) echo "$path (a program)" ;;\n', "", "config_not_data"),
    ('            -*) echo "$path" | grep -q -E "$CONFIG_PLACES" || echo "$path" ;;', "            -*) ;;", "config_not_data"),
    ('            l*) case "$to" in /etc/ivx/target.d/*) ;; *) echo "$path (a link to $to)" ;; esac', "            l*) :", "config_not_data"),
    ('    [ -n "$bad" ] || configured "$1" || bad="$bad its-configuration"\n', "", "config_not_taken"),
    ('    [ ! -f "$AT/$now/bundle" ] || field "$AT/$now" config', '    true || field "$AT/$now" config', "config_good"),
    ('sleep "$APART"', "true", "apart"),
    ("        theia-tree list >/dev/null 2>&1 || true", "        true", "apart"),
    ('rc=0; said=$(theia-tree reload --check "$g" 2>&1) || rc=$?', "rc=1; said=", "gives_up"),
    ('            case "$rc:$said" in', '            case "0:" in', "gives_up"),
    ("                until theia-tree list >/dev/null 2>&1 ||", "                until true ||", "gives_up"),
    ("        until theia-tree list >/dev/null 2>&1 || [ \"$(date +%s)\" -ge \"$until\" ]; do sleep 1; done\n    done", "        until true; do sleep 1; done\n    done", "gives_up"),
    ('        [ "$rc" = 3 ] && [ "$(date +%s)" -lt "$until" ] || break\n        until theia-tree list', '        break\n        until theia-tree list', "gives_up"),
    ('                [ "$rc" = 3 ] && [ "$(date +%s)" -lt "$until" ] || break', "                break", "gives_up"),
    ("udevadm control --reload && udevadm trigger --action=add && udevadm settle -t 20", "true", "once"),
    ("SYSTEMD_OFFLINE=1 rpm -U", "rpm -U", "once"),
    ('|| systemctl start "$u" || true', "|| true", "once"),
    ('        [ "$STATE" != check ] || was=$(given "$package" "$name")\n', "", "station"),
    ('[ -z "$(not_as "$AT/$now")" ] || of=changed', "true", "station_not_known"),
    ('$1 == "is" && !($2 in of)', '$1 == "is"', "station"),
    ('[ -f "$AT/$2/bundle" ] && take_out "$AT/$2"', "true", "nothing"),
    (' || { [ "$(in_state current)" = nothing ] && theia-state --is RUNNING >/dev/null 2>&1; }', "", "nothing"),
    ('[ "$(in_state current)" = nothing ] && theia-state --is RUNNING', "theia-state --is RUNNING", "nothing"),
    ('[ "$(in_state current)" = nothing ] && [ -z "$(whose "$1" "$package")" ] && [ -s "$KEY" ]', "false", "nothing_rights"),
    ('[ "$(in_state current)" = nothing ] && [ -z "$(whose "$1" "$package")" ] && [ -s "$KEY" ]', '[ "$(in_state current)" = nothing ]', "nothing_rights"),
    ("""    for one in $rights; do rm -f /etc/ivx/vehicle/"$one".token /etc/ivx/vehicle/"$one".scope; done\n""", "", "nothing"),
    ('    [ -z "$folders" ] || systemd-tmpfiles --create $folders || return 1\n', "", "bare"),
    ('|| of=$(plugins_of "$1" "$one")', "|| true", "set_package"),
    ('[ "$one" != "$2" ]; then\n        file=$(list_of "$1" | sed -n "s/^package $2 [^ ]* [^ ]* //p")\n        !', '[ "$one" != "$2" ]; then\n        false &&', "set_package"),
    ("own=$(sed -n 's/^package ivx-vehicle-domains", "own=$(sed -n 's/^none", "new_domain"),
    ('&& index(ids, " " owner[i] " ")) mine = 1', ") mine = 1", "not_its_own"),
    ('&& !index(ids, " " owner[i] " ")) good = 0', "&& 0) good = 0", "not_its_own"),
    ("within(path, domain[i]) || within(domain[i], path)", "within(path, domain[i])", "not_its_own"),
    ('index(a, b ".") == 1 }', "index(a, b) == 1 }", "not_its_own"),
    ('$0 ~ /^(read|actuate):', '$0 ~ /^(read|actuate|provide):', "not_its_own"),
    ('[ "$(rpm -qf --qf \'%{NAME}\' "/etc/ivx/vehicle/$name.scope" 2>/dev/null)" != "$package" ] ||', "", "no_plugin"),
    ('tokens "$1" "${2:-}" || return 1', ":", "rights"),
    ('|| rm -f /etc/ivx/vehicle/"$one".token', "|| true", "rights_gone"),
    ('[ -s "$KEY" ] || return 0', ":", "no_key"),
    ('[ "${one:-0}" -le "$now" ] || now=$one', ":", "wrong_clock"),
    ("    rm -rf /var/lib/ivx/plugins/.off\n", "", "persons"),
    ('[ -n "$(whose "$AT/$now" "$p")" ] || grep -q -x -F -e "gone $p" "$NEW/bundle" || lacks="$lacks $p"', ":", "alone"),
    ('[ -n "$(whose "$AT/$now" "$p")" ] || grep', "grep", "lacks"),
    ('mv "$ADDED/$p" "$ADDED/.off/$p"', ":", "persons"),
    ("&& put_back &&", "&&", "persons_cut"),
    ('parked || no "not', 'parked || say "not', "not_parked"),
    ('|| p="$(basename "$d"),-of-no-package"', '|| p=""', "stray"),
    ('[ "$(field "$NEW" theia)" = "$has" ] ||', "true ||", "theia"),
    ('[ "${from#* }" = "$(digest "$AT/$now")" ]', "true", "partial_elsewhere"),
    ('has=$(not_as "$AT/$now" | cut -d\' \' -f1)', "has=", "partial_elsewhere"),
    ('if [ -n "$(field "$3" from)" ]; then', "if false; then", "partial"),
    ('{ differ "$1" "$2"; not_as "$1" | cut -d\' \' -f2; }', "true", "partial"),
    ('"$AT/$1" "$AT/$2" "$AT/$2"', '"$AT/$1" "$AT/$2" "$AT/$1"', "partial_bad"),
    ('grep -q -x -F -e "gone $p" "$NEW/bundle" ||', "true ||", "library_goes"),
    ('        rpm --dbpath "$at" -e --test $3 2>&1 || echo "rpm refuses to take out: $3"\n', "", "library_needed"),
    ('        [ -z "$has" ] || no "refused: this car says'.replace("        [ -z", "    [ -z").replace("this car says", "this car's bundle is"), '    true || no "', "beside"),
    ('[ -z "$not" ] || no "refused: built with', 'true || no "refused: built with', "qt"),
    ('[ -z "$not" ] || { echo', "true || { echo", "mixed"),
    ("sha256sum -c --quiet - >/dev/null 2>&1", "cat >/dev/null", "damaged"),
    ('[ -n "$now" ] && whole "$AT/$now"; }', '[ -n "$now" ]; }', "spoiled_way_back"),
    ('theia-tree reload --check "$g" || : > "$AT/.fails.$g"', 'theia-tree reload --check "$g" || true', "does_not_run"),
    ('[ ! -e "$AT/.fails.$g" ] || {', 'true || {', "does_not_run"),
    ("until=$((checked + WAIT))", "until=$((since + WAIT))", "slow"),
    ("|| echo \"starts again and again\"", "|| true", "broken"),
    ("|| { echo failed; return; }", "|| true", "broken"),
    ("- ${c#*=}))", "))", "life_before"),
    ("grep -q 'home shown'", "true", "does_not_run"),
    ('[ "$was" = "$(pids $list)" ] ||', "true ||", "does_not_run"),
    ('|| rpm -e --nodeps "$former_only" || return 1', "|| true", "new_plugin_back"),
    ("&& give_back &&", "&&", "kept"),
    ('write mark "$now $name\\n"', ":", "cut_nina_car_core_2"),
    ('&& rm -f "$AT/mark" && sync', "&& sync", "does_not_run"),
    ('if [ "$(in_state current)" = "$name" ]; then\n        rm', "if false; then\n        rm", "cut_in_commit"),
    ('runs "$AT/$former" || no', 'runs "$AT/$former" || say', "back_fails"),
]


def run(shop, name, module=MODULE):
    """(None or what is wrong, what was said)"""
    with tempfile.TemporaryDirectory() as t:
        car = None
        try:
            car = Car(shop, module, pathlib.Path(t))
            CASES[name](car)
            return None, car.said
        except (AssertionError, FileNotFoundError, subprocess.TimeoutExpired) as e:
            return f"{type(e).__name__}: {e}"[:600], car.said if car else ""


def main():
    with tempfile.TemporaryDirectory() as t:
        shop = Shop(pathlib.Path(t))
        if sys.argv[1:]:
            wrong, said = run(shop, sys.argv[1])
            print(said, wrong or "PASS", sep="\n")
            return bool(wrong)
        bad = 0
        with concurrent.futures.ThreadPoolExecutor(12) as pool:
            for name, (wrong, _) in zip(CASES, pool.map(lambda n: run(shop, n), CASES)):
                bad += bool(wrong)
                print("FAIL" if wrong else "PASS", name, "-", CASES[name].__doc__, wrong or "")
            for a, _, _ in CONTROLS:
                assert MODULE.count(a) == 1, f"{MODULE.count(a)} times in the module: {a}"
            for (a, _, case), (wrong, _) in zip(CONTROLS, pool.map(lambda c: run(shop, c[2], MODULE.replace(c[0], c[1])), CONTROLS)):
                bad += not wrong
                print("seen" if wrong else "NOT SEEN", f"by {case} without:", a.split("\n")[0][:90])
        if os.environ.get("IVX"):
            import yaml
            rows = [f"{v['alone']} {v['domain']} {v['owner']}" for v in yaml.safe_load(open(os.environ["IVX"] + "/manifests/addresses.yaml"))["vehicle"]]
            same = rows == [x for x in (FILES / "vehicle-domains").read_text().splitlines() if x[0] != "#"]
            bad += not same
            print("PASS" if same else "FAIL", "vehicle-domains are the ledger's rows")
        print("ALL GOOD" if not bad else f"{bad} WRONG")
        return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
