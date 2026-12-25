"""ivx-bundle on the build machine: the module itself and the real rpm in a small root of their own; systemd and Theia are played.

    python3 host.py            every case; then each rule taken away in turn, and its case must fail
    python3 host.py CASE       one, with what the module said

Needs bwrap, rpm and rpmbuild. A power cut is kill -9 of all that runs there, out of a package's own scriptlet: what the disk had not
written yet is not lost by that, as it would be in a car.
"""
import base64
import concurrent.futures
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
FILES = HERE.parents[1] / "recipes-mender/ivx-update-modules/files"
MODULE = (FILES / "ivx-bundle").read_text()
LIST = FILES / "ivx-bundle-list"

PLAYED = {
    # A program says in its own file how it does: good, bad (does not run), flaps (starts again and again), dark (no Home).
    "systemctl": r"""#!/bin/sh
P=/var/play; how() { cat /usr/libexec/ivx/${1%.service} 2>/dev/null || echo gone; }
for u in "$@"; do :; done
case "$1" in
daemon-reload) if [ -e $P/cut-start ]; then rm $P/cut-start; kill -9 -1; fi ;;
is-enabled) [ "$u" != off.service ] ;;
restart) shift; for u in "$@"; do echo $(($(cat $P/$u 2>/dev/null || echo 0) + 1)) > $P/$u; done ;;
is-active) case "$(how $u)" in *bad*|gone) exit 3 ;; esac ;;
show) case "$(how $u)" in *flaps*) echo $(($(cat $P/$u) + 1)) > $P/$u ;; esac; echo "MainPID=$(cat $P/$u)" ;;
esac
""",
    "journalctl": r"""#!/bin/sh
grep -q dark /usr/libexec/ivx/ivx-system-ui || echo "ivx-system-ui: home shown"
""",
    "theia-tree": r"""#!/bin/sh
echo "$*" >> /var/play/tree
[ "$2" = --check ] || exit 0
[ -e /usr/lib/theia/tree.d/$3.json ] && ! grep -q bad /usr/libexec/ivx/$3
""",
}
PLAYED["theia-state"] = """#!/bin/sh
echo x >> /var/play/asked
s=$(cat /var/play/car)
[ "$s" != later ] || { [ $(wc -l < /var/play/asked) -gt 2 ] && s=PARKED; }
[ "$s" = "$2" ]
"""
PLAYED["sleep"] = "#!/bin/sh\nexec /usr/bin/sleep 0.2\n"
CUT = "if [ -e /var/play/%s ]; then rm /var/play/%s; kill -9 -1; fi"


def package(out, name, version, how="good", needs="", files=()):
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
                    + ("Provides: /bin/sh\n" if name == "theia-runtime" else "")      # some package of the car has it
                    + f"%description\nx\n%install\nmkdir -p %{{buildroot}}\ncp -r {root}/. %{{buildroot}}/\n"
                    f"%post\n{CUT % (cut, cut)}\n%files\n" + "\n".join(files) + "\n"
                    + ("/usr/share/ivx/plugins/" + name.removeprefix("ivx-plugin-") + "\n" if name.startswith("ivx-plugin-") else ""))
    r = subprocess.run(["rpmbuild", "-bb", "--quiet", "--define", f"_topdir {out}/b-{name}-{version}", "--define", f"_rpmdir {out}/rpms", str(spec)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out / "rpms/noarch" / f"{name}-{version}-r0.noarch.rpm"


def unit(name):
    return f"/usr/lib/systemd/system/{name}.service"


def plugin(out, name, version, how="good", *more):
    return package(out, f"ivx-plugin-{name}", version, how, f"ivx-system-ui = {version}",
                   [f"/usr/share/ivx/plugins/{name}/plugin.yaml", f"/usr/lib/theia/tree.d/ivx-plugin-{name}.json", *more])


class Shop:
    """The packages and bundles of all cases, made once."""

    def __init__(self, out):
        self.out = out
        for d in (out, out / "same", out / "wider"):
            (d / "rpms/noarch").mkdir(parents=True)      # or two rpmbuilds make it at once, and one fails
        jobs = {}
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            for v, ui, core, radio in (
                    ("1", "good", "good", "good"), ("2", "good", "good", "good"), ("3", "good", "good", "bad"), ("4", "dark", "good", "good"),
                    ("5", "good", "flaps", "good"), ("6", "good", "bad", "good")):
                jobs["ui" + v] = pool.submit(package, out, "ivx-system-ui", v, ui, "", [unit("ivx-system-ui")])
                jobs["core" + v] = pool.submit(package, out, "nina-car-core", v, core, "", [unit("nina-car-core")])
                jobs["radio" + v] = pool.submit(plugin, out, "radio", v, radio)
                jobs["news" + v] = pool.submit(plugin, out, "news", v)
            jobs["maps3"] = pool.submit(plugin, out, "maps", "3")
            jobs["maps2"] = pool.submit(plugin, out, "maps", "2")
            for k, scope in (("same", "# as ever\ngroup:theia\nread:Vehicle.Speed\nactuate:Vehicle.Cabin.A # and\n"), ("wider", "read:Vehicle.Speed read:Vehicle.Cabin.B\n")):
                jobs["news" + k] = pool.submit(plugin, out / k, "news", "2", "good", ("/etc/ivx/vehicle/news.scope", scope))
            jobs["theia"] = pool.submit(package, out, "theia-runtime", "0.3.3")
            jobs["qt"] = pool.submit(package, out, "qtbase", "6.12.0")
            self.rpm = {k: j.result() for k, j in jobs.items()}
        self.bundles = {}
        for v in "123456":
            self.bundle(v, *(p + v for p in ("ui", "core", "radio", "news")))
        self.bundle("more", "ui2", "core2", "radio2", "news2", "maps2")
        self.bundle("morebad", "ui3", "core3", "radio3", "news3", "maps3")
        self.bundle("less", "ui2", "core2", "news2")
        self.bundle("lessbad", "ui4", "core4", "news4")
        self.bundle("alone", "ui2")
        self.bundle("mixed", "ui2", "core2", "radio1", "news2")
        self.bundle("same", "ui2", "core2", "radio2", "newssame")
        self.bundle("wider", "ui2", "core2", "radio2", "newswider")
        self.bundle("othertheia", "ui2", "core2", "radio2", "news2", theia="0.4.0")
        self.bundle("otherqt", "ui2", "core2", "radio2", "news2", qt="6.13.0")

    def bundle(self, name, *parts, theia="0.3.3", qt="6.12.0"):
        d = self.bundles[name] = self.out / "bundles" / name
        d.mkdir(parents=True)
        for p in parts:
            shutil.copy(self.rpm[p], d)
        subprocess.run([str(LIST), "b" + name, theia, qt, str(d)], check=True, stderr=subprocess.DEVNULL)


class Car:
    """The part of a car that the module sees, as an image with bundle 1 leaves it."""

    def __init__(self, shop, module, at, own_bundle=True):
        self.shop, self.at, self.said = shop, at, ""
        for d in ("libexec/ivx", "share-ivx/plugins", "theia/tree.d", "system", "var/play", "var/lib/ivx/bundles", "var/lib/ivx/plugins",
                  "var/lib/ivx-plugin-state/radio", "var/root", "bin", "etc/vehicle"):
            (at / d).mkdir(parents=True)
        for name, text in {**PLAYED, "ivx-bundle": module}.items():
            (at / "bin" / name).write_text(text)
            (at / "bin" / name).chmod(0o755)
        (at / "var/lib/ivx-plugin-state/radio/station").write_text("one\n")
        (at / "var/play/car").write_text("PARKED\n")
        self.sh("rpm -U /shop/rpms/noarch/theia-runtime-0.3.3-r0.noarch.rpm /shop/rpms/noarch/qtbase-6.12.0-r0.noarch.rpm /shop/bundles/1/*.rpm")
        self.sh("systemctl restart ivx-system-ui.service nina-car-core.service")
        assert self.has() == all_of("1"), "the played car was not made: " + self.said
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
                            "--bind", f"{a}/system", "/usr/lib/systemd/system", "--bind", f"{a}/var", "/var", "--bind", f"{a}/etc", "/etc/ivx", "--ro-bind", str(self.shop.out), "/shop",
                            "--ro-bind", f"{a}/bin", "/car", "--clearenv", "--setenv", "PATH", "/car:/usr/bin:/usr/sbin", "--setenv", "HOME", "/var/root",
                            "--setenv", "IVX_BUNDLE_WAIT_S", "2", "--setenv", "IVX_BUNDLE_STABLE_S", "0", "--setenv", "IVX_BUNDLE_PARKED_S", "3", "sh", "-c", command],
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
        for name, version in out.items():
            assert (self.at / "libexec/ivx" / name).read_text().split()[0] == version, f"{name}: rpm says {version}, the disk not"
        assert {f.name for f in (self.at / "libexec/ivx").iterdir()} == set(out), "a file that no package has"
        return {k.removeprefix("ivx-plugin-"): v for k, v in out.items() if k not in ("theia-runtime", "qtbase")}

    def state(self):
        d = self.at / "var/lib/ivx/bundles"
        return ((d / "state").read_text().split()[1::2] if (d / "state").exists() else None, (d / "mark").exists(), sorted(x.name for x in d.iterdir() if x.is_dir()))

    def station(self, text=None):
        f = self.at / "var/lib/ivx-plugin-state/radio/station"
        if text:
            f.write_text(text + "\n")
        return f.read_text().strip()


def all_of(v, *more):
    return {k: v for k in ("ivx-system-ui", "nina-car-core", "radio", "news", *more)}


ONE = (["b1", "-"], False, ["b1"])


def untouched(car):
    assert car.has() == all_of("1") and car.state() == ONE, (car.has(), car.state())
    assert not (car.at / "var/play/tree").exists(), "something was started anew"


# ---- the cases ----------------------------------------------------------------------

def good(car):
    """a good bundle, then a further one, then back to an older one"""
    assert car.mender("2") and car.has() == all_of("2") and car.state() == (["b2", "b1"], False, ["b1", "b2"]), car.state()
    assert "--check ivx-plugin-radio" in (car.at / "var/play/tree").read_text()
    assert car.mender("more") and car.has() == all_of("2", "maps") and car.state() == (["bmore", "b2"], False, ["b2", "bmore"]), car.state()
    assert car.station() == "one"


def older(car):
    """a deployment may put an older one in its place"""
    assert car.mender("2") and car.mender("1") and car.has() == all_of("1") and car.state()[0] == ["b1", "b2"]


def off(car):
    d = car.at / "var/lib/ivx/bundles/off"
    return d.read_text().splitlines() if d.exists() else []


def lacks(car):
    """a plugin of the car that the bundle does not have: switched off, by its name, and on again when one has it"""
    assert car.mender("less") and off(car) == ["radio The radio"], off(car)
    has = all_of("2")
    del has["radio"]
    assert car.has() == has and car.state() == (["bless", "b1"], False, ["b1", "bless"]), car.has()
    assert car.mender("2") and car.has() == all_of("2") and off(car) == []


def lacks_back(car):
    """back from a bundle that lacks one: it is there again"""
    assert not car.mender("lessbad") and car.rolled == 0 and car.has() == all_of("1") and off(car) == [] and car.state() == ONE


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
    """a plugin that a person installed: put aside whole, said, and back with the former bundle"""
    d = car.at / "var/lib/ivx/plugins"
    (d / "chess").mkdir()
    (d / "chess/plugin.yaml").write_text('name: chess\nview:\n  title: "Chess for two"  # a remark\n')
    assert not car.mender("3") and car.rolled == 0 and (d / "chess/plugin.yaml").exists() and off(car) == [], car.said
    assert car.mender("2") and off(car) == ["chess Chess for two"] and not (d / "chess").exists() and "for two" in (d / ".off/chess/plugin.yaml").read_text()
    assert car.mender("more") and off(car) == ["chess Chess for two"]
    assert car.mender("less") and off(car) == ["chess Chess for two", "maps The maps", "radio The radio"], off(car)


def persons_cut(car):
    """the power goes after a person's plugin was put aside: it is back"""
    d = car.at / "var/lib/ivx/plugins"
    (d / "chess").mkdir()
    car.mender("2", cut="start")
    assert not (d / "chess").exists()
    car.starts()
    assert (d / "chess").exists() and off(car) == [] and car.has() == all_of("1")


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


def qt(car):
    """for another Qt"""
    assert not car.mender("otherqt") and "built for qt 6.13.0" in car.said
    untouched(car)


def damaged(car):
    """a package that is damaged; one that rpm takes and that is not the listed one; a file more; a list with a path in it"""
    for how in ("sed -i -E '/plugin-news/s/[0-9a-f]{64}/'$(printf %064d 0)/ files/bundle", "printf x >> files/ivx-plugin-news*", "touch files/more.rpm", "sed -i 's, ivx-plugin-news.rpm, ../ivx-plugin-news.rpm,' files/bundle"):
        car.sh("rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/2 /var/work/files; cd /var/work; " + how)
        assert not car.go_on() and "not whole" in car.said, how
        untouched(car)
        car.said = ""


def token(car, scopes):
    claims = base64.urlsafe_b64encode(json.dumps({"sub": "news", "scope": scopes, "?": "~~~"}, separators=(",", ":")).encode()).rstrip(b"=")
    (car.at / "etc/vehicle/news.token").write_bytes(b"x." + claims + b".x")


def asks_more(car):
    """a plugin that asks for more of the vehicle than its token allows, or has no token: refused. For as much, or for less: in"""
    for scopes in ("read:Vehicle.Speed actuate:Vehicle.Cabin.A", "read:Vehicle.Cabin", None):
        if scopes:
            token(car, scopes)
        else:
            (car.at / "etc/vehicle/news.token").unlink()
        assert not car.mender("wider") and "allows (news )" in car.said, scopes
        untouched(car)
        car.said = ""
    token(car, "actuate:Vehicle.Cabin.A read:Vehicle.Other read:Vehicle.Speed")
    assert car.mender("same") and car.has() == all_of("2")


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


def new_plugin_back(car):
    """back from a bundle that brought a plugin more: it is gone again"""
    assert not car.mender("morebad") and car.rolled == 0 and car.has() == all_of("1") and car.state() == ONE, car.has()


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
        assert car.mender("2") and car.has() == all_of("2")                      # and the next one goes in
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


CASES = {f.__name__: f for f in (good, older, lacks, lacks_back, not_parked, parked_later, alone, persons, persons_cut, stray, mixed, theia, qt, asks_more, damaged, no_way_back, spoiled_way_back, does_not_run, new_plugin_back,
                                 kept, rolled_back_after_commit, back_fails, cut_twice, cut_in_commit)}
CASES |= {"cut_" + p.replace("-", "_"): cut(p) for p in ("ivx-system-ui-2", "nina-car-core-2", "ivx-plugin-news-2", "ivx-plugin-maps-2", "start")}

# Each rule taken away: (what is replaced, by what, the case that must see it)
CONTROLS = [
    ('! echo "$wants" | grep -q -v -x -F -e "$has" ||', "true ||", "asks_more"),
    ('[ -n "$wants" ] && [ -n "$has" ] &&', '[ -n "$wants" ] && [ -z "$has" ] ||', "asks_more"),
    ('else lacks="$lacks $p"; fi', "fi", "alone"),
    ('goes="$goes$(for w in $was; do titled "$PLUGINS/$w"; done)$LF"', ":", "lacks"),
    ('mv "$ADDED/$p" "$ADDED/.off/$p"', ":", "persons"),
    ("&& switch_on &&", "&&", "persons_cut"),
    ('parked || no "not', 'parked || say "not', "not_parked"),
    ('|| p="$(basename "$d"),-of-no-package"', '|| p=""', "stray"),
    ('[ "$(field "$NEW" "${one% *}")" = "$has" ] ||', "true ||", "theia"),
    ("sha256sum -c --quiet - >/dev/null 2>&1", "cat >/dev/null", "damaged"),
    ('[ -n "$now" ] && whole "$AT/$now" ||', '[ -n "$now" ] ||', "spoiled_way_back"),
    ('theia-tree reload --check "$g" || : > "$AT/.fails.$g"', 'theia-tree reload --check "$g" || true', "does_not_run"),
    ('[ ! -e "$AT/.fails.$g" ] || {', 'true || {', "does_not_run"),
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
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            for name, (wrong, _) in zip(CASES, pool.map(lambda n: run(shop, n), CASES)):
                bad += bool(wrong)
                print("FAIL" if wrong else "PASS", name, "-", CASES[name].__doc__, wrong or "")
            for a, _, _ in CONTROLS:
                assert MODULE.count(a) == 1, f"{MODULE.count(a)} times in the module: {a}"
            for (a, _, case), (wrong, _) in zip(CONTROLS, pool.map(lambda c: run(shop, c[2], MODULE.replace(c[0], c[1])), CONTROLS)):
                bad += not wrong
                print("seen" if wrong else "NOT SEEN", f"by {case} without:", a.split("\n")[0][:90])
        print("ALL GOOD" if not bad else f"{bad} WRONG")
        return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
