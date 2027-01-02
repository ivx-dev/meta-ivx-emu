"""ivx-bundle on the build machine: the module itself and the real rpm in a small root of their own; systemd and Theia are played.

    python3 host.py            every case; then each rule taken away in turn, and its case must fail
    python3 host.py CASE...    these, one after the other, with what the module said
    IVX_TEST_JOBS=1            how many at once (2)
    IVX=<ivx checkout>         vehicle-domains too, against the ledger there
    MENDER_ARTIFACT=<file>     where that tool is, if it is not on PATH: the cases of one plugin alone need the real one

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
import time

HERE = pathlib.Path(__file__).resolve().parent
FILES = HERE.parents[1] / "recipes-mender/ivx-update-modules/files"
MODULE = (FILES / "ivx-bundle").read_text()
LIST = FILES / "ivx-bundle-list"
# The rights that the news have in each version, and whose the played car's domains are.
RIGHTS = "group:ivx-news read:Vehicle.Speed actuate:Vehicle.Cabin.News.A"
DOMAINS = "# played\nsets Vehicle.Cabin.News news\nsets Vehicle.Cabin.Radio radio\nreads Vehicle.Place maps\nprovides Vehicle.Cabin.Day nina-day\nprovides Vehicle.Cabin.Wide.* nina-day\nprovides Vehicle.Cabin.DayNight nina-car-daynight\nprovides Vehicle.Cabin.DayNight.A nina-other\n"
WIDER = "# more\ngroup:ivx-news\nread:Vehicle.Speed read:Vehicle.Cabin.*\nactuate:Vehicle.Cabin.News.A # and\nactuate:Vehicle.Cabin.News.B\n"
WRONG = {"others": "actuate:Vehicle.Cabin.Radio.A", "nobodys": "actuate:Vehicle.Cabin.Newspaper", "above": "actuate:Vehicle.Cabin.*", "place": "read:Vehicle.Place.Latitude",
         "aboveplace": "read:Vehicle.*", "hidden": "read:Vehicle.*.Latitude", "all": "read", "provides": "provide:Vehicle.Cabin.News.A", "providesday": "provide:Vehicle.Cabin.Day", "providesall": "provide", "quote": 'read:Vehicle.A","x":"', "dngroup": "group:nina-daynight read:Vehicle.Speed", "nogroup": "group:others read:Vehicle.A", "othersgroup": "group:ivx-radio read:Vehicle.Speed", "theiasgroup": "group:theia read:Vehicle.Speed", "empty": "# none"}

FOLDER = ("/usr/lib/tmpfiles.d/ivx-plugin-maps.conf", "# maps\nd /var/lib/ivx-plugin-state 0755 root root -\nd /var/lib/ivx-plugin-state/maps 0750 ivx-maps ivx-maps -")

QT = "libQt6Core.so.6(Qt_6_PRIVATE_API)(64bit)"        # all that rpm knows of it, in every Qt 6

WAITS = (("/usr/lib/udev/rules.d/90-maps.rules", "# x"), ("/usr/lib/systemd/system/maps.path", "[Path]"), ("/usr/share/wireplumber/scripts/ivx/x.lua", "-- x"))

PLAYED = {
    # A program says in its own file how it does: good, bad (does not run), flaps (another process at each look),
    # dark (no Home), dies (systemd starts it again and again), failed (systemd gave it up), lone (not beside lib1), falls (a Theia group that restarts and restarts), late (up after 3 s, at the fourth look, and Theia's groups take long).
    "systemctl": r"""#!/bin/sh
P=/var/play; [ -z "$SYSTEMD_OFFLINE" ] || exit 0
how() { n=${1%.service}; [ $n != tailscaled ] || n=tailscale; cat /usr/libexec/ivx/$n 2>/dev/null || cat /usr/libexec/ivx/${n#ivx-plugin-}/${n#ivx-plugin-} 2>/dev/null || echo gone; }
for u in "$@"; do :; done
theia() {   # the supervisor and its two programs anew; how: what the theia-services on the disk says
    n=$(($(cat $P/theia 2>/dev/null || echo 0) + 1)); echo $n > $P/theia; rm -rf /var/proc; mkdir /var/proc
    h=$(cat /usr/libexec/ivx/theia-services)
    i=0; for x in supervisor com ucm; do
        i=$((i + 1))
        case "$h $x" in *bad*ucm | *nocar*com) continue ;; esac
        [ "$x" != com ] || [ ! -e $P/no-certificate ] || continue
        mkdir /var/proc/$n$i; ln -s /opt/theia/bin/$x /var/proc/$n$i/exe
    done
}
case "$1 $2" in "restart theia-supervisor.service") theia; exit ;; esac
case "$1" in
daemon-reload) if [ -e $P/cut-start ]; then rm $P/cut-start; kill -9 -1; fi ;;
is-enabled) case " $* " in *" -q "*) exit 0 ;; esac; if [ "$u" = ivx-asked.service ]; then echo static; else echo enabled; fi ;;      # both exit 0, as systemd has it
start | try-restart) echo "$*" >> $P/begun ;;
stop) echo "$u" >> $P/stopped ;;
mask | unmask) echo "$1 $2 $u" >> $P/masks ;;
restart) shift; for u in "$@"; do [ "$u" != ivx-vehicle-key.service ] || /usr/libexec/ivx/vehicle-key || exit 1; [ "$u" != connman.service ] || how $u > $P/way; echo $(($(cat $P/$u 2>/dev/null || echo 0) + 1)) > $P/$u; done ;;
is-active) case "$(how $u)" in *bad*|*dies*|*failed*|gone) exit 3 ;; *late*) echo x >> $P/$u.looks; [ $(wc -l < $P/$u.looks) -gt 3 ] ;; esac ;;
is-failed) case "$(how $u)" in *failed*) ;; *) exit 1 ;; esac ;;
show) case "$(how $u)" in *flaps*|*dies*) echo $(($(cat $P/$u) + 1)) > $P/$u ;; esac; echo "MainPID=$(cat $P/$u)"; echo "NRestarts=$(cat $P/$u)" ;;
esac
""",
    "journalctl": r"""#!/bin/sh
[ ! -e /var/play/dark ] || [ "$(cat /var/play/ivx-system-ui.service)" -gt "$(cat /var/play/dark)" ] || exit 0    # dark up to that start
grep -q dark /usr/libexec/ivx/ivx-system-ui || echo "ivx-system-ui: home shown"
""",
    "theia-tree": r"""#!/bin/sh
[ "$1" != list ] || echo list >> /var/asked
[ "$2" != --check ] || echo "check $3" >> /var/asked
echo "$*" >> /var/play/tree
[ ! -e /var/play/tree-refuses ] || { rm /var/play/tree-refuses; echo "theia-tree: a file is none" >&2; exit 1; }
[ ! -e /var/play/gives-up ] || [ "$2" != --check ] || { mv /var/play/gives-up /var/play/away; exit 1; }
[ ! -e /var/play/away-first ] || [ "$1" != reload ] || [ -n "$2" ] || { mv /var/play/away-first /var/play/away; exit 3; }
[ ! -e /var/play/away ] || { [ "$1" != list ] || echo >> /var/play/away; [ $(wc -l < /var/play/away) -lt 5 ] || rm /var/play/away; exit 3; }
[ ! -e /var/play/away-again ] || [ "$2" != --check ] || { mv /var/play/away-again /var/play/away; exit 3; }
[ "$2" = --check ] || exit 0
! grep -q late /usr/libexec/ivx/ivx-system-ui || sleep 3
# theia-tree's own words (platform/supervisor/tree/theia_tree.cc)
p=/usr/libexec/ivx/$3; [ -f $p ] || p=/usr/libexec/ivx/${3#ivx-}/${3#ivx-}
! grep -q falls $p 2>/dev/null || { echo "theia-tree: $3: no 10 s without a restart within 60 s" >&2; exit 1; }
! { grep -q lone $p && [ -e /usr/libexec/ivx/lib1 ]; } 2>/dev/null || { echo "theia-tree: $3: '$3' does not run within 60 s" >&2; exit 1; }
[ -e /usr/lib/theia/tree.d/$3.json ] && ! grep -q bad $p || { echo "theia-tree: $3: '$3' does not run within 60 s" >&2; exit 1; }
""",
}
PLAYED["theia-state"] = """#!/bin/sh
echo x >> /var/play/asked
s=$(cat /var/play/car)
[ "$s" != later ] || { [ $(wc -l < /var/play/asked) -gt 2 ] && s=PARKED; }
[ "$s" = "$2" ]
"""
# oFono on the system bus, as busctl --json=short gives its answers. calls: how many questions more see a call on; no-ofono: it is not
# there; bus-hangs: it does not answer; bus-garbles: what it says cannot be read; calls-garble: its calls are not a list; cut-call: the
# power goes while it is asked.
PLAYED["busctl"] = """#!/bin/sh
P=/var/play
echo "$*" >> $P/bus
if [ -e $P/cut-call ]; then rm $P/cut-call; kill -9 -1; fi
[ ! -e $P/no-ofono ] || { echo "Call failed: The name org.ofono was not provided by any .service files" >&2; exit 1; }
[ ! -e $P/bus-hangs ] || exec /usr/bin/sleep 600
[ ! -e $P/bus-garbles ] || { echo '{"type":"a(oa{sv})","data":[[["/phonesim",{}]]]' ; exit 0; }
[ ! -e $P/calls-garble ] || case "$*" in *GetCalls) echo '{"type":"s","data":["busy"]}'; exit 0 ;; esac
case "$*" in
*" / org.ofono.Manager GetModems") echo '{"type":"a(oa{sv})","data":[[["/phonesim",{"Online":{"type":"b","data":true}}]]]}' ;;
*" /phonesim org.ofono.VoiceCallManager GetCalls")
    n=$(cat $P/calls 2>/dev/null || echo 0)
    if [ "$n" -gt 0 ]; then
        echo $((n - 1)) > $P/calls
        echo '{"type":"a(oa{sv})","data":[[["/phonesim/voicecall01",{"State":{"type":"s","data":"active"}}]]]}'
    else echo '{"type":"a(oa{sv})","data":[[]]}'; fi ;;
*) echo "Unknown method or interface" >&2; exit 1 ;;
esac
"""
PLAYED["systemd-tmpfiles"] = """#!/bin/sh
[ "$1" = --create ] && shift || exit 1
for f in "$@"; do
    [ "$f" = - ] && from=/dev/stdin || from=/usr/lib/tmpfiles.d/$f
    while read -r kind folder more; do [ "$kind" != d ] || { mkdir -p "$folder" && { [ "$f" != - ] || echo "$folder $more" >> /var/play/said-folders; }; }; done < $from || exit 1
done
if [ -e /var/play/cut-folders ]; then rm /var/play/cut-folders; kill -9 -1; fi
"""
PLAYED["useradd"] = """#!/bin/sh
for u in "$@"; do :; done
w=; while [ $# -gt 0 ]; do [ "$1" != --comment ] || w=$2; shift; done
[ ! -e /var/play/no-useradd ] || exit 4
n=$(($(wc -l < /etc/passwd) + 700)); echo "$u:x:$n:$n:$w:/nonexistent:/sbin/nologin" >> /etc/passwd; echo "$u:x:$n:" >> /etc/group; echo "$u" >> /var/play/users
"""
PLAYED["chown"] = '#!/bin/sh\necho "$*" >> /var/play/chowned\n'      # one user only is known where this runs
PLAYED["chgrp"] = '#!/bin/sh\n[ "$1" = 0 ] || cut -d: -f1 /etc/group | grep -q -x -F -e "$1" || { echo "chgrp: invalid group: $1" >&2; exit 1; }\necho "$1" >> /var/play/grouped\n[ "$1" != 0 ] || exec /usr/bin/chgrp "$@"\n'
# So whose a file is: root's, and of the group last given. token-group: her helper's is of another one; token-mode: it is open to all.
PLAYED["stat"] = """#!/bin/sh
[ "$1 $2" = "-c %U:%G %a" ] || exec /usr/bin/stat "$@"
g=$(tail -n 1 /var/play/grouped); [ "$g" != 0 ] || g=root
if [ "$g" = nina-daynight ]; then
    [ ! -e /var/play/token-mode ] || chmod 0644 "$3"
    [ ! -e /var/play/token-group ] || g=staff
fi
echo "root:$g $(/usr/bin/stat -c %a "$3")"
"""
# The way out as the connman that runs leaves it (way: what it is, written when it starts; none: the image's). offline: the car had none before.
WAY = """#!/bin/sh
P=/var/play; w=$(cat $P/way 2>/dev/null)
[ ! -e $P/offline ] || exit 4
case "$w" in *%s*) exit 4 ;; *later*) echo x >> $P/looked; [ $(wc -l < $P/looked) -gt 6 ] || exit 4 ;; *falls*) echo x >> $P/looked; [ $(wc -l < $P/looked) -lt 3 ] || exit 4 ;; esac
"""
PLAYED["ip"] = ("#!/bin/sh\n[ ! -e /var/play/last-route ] || echo 'default dev eth0 metric 4294965247'\n" + WAY % "noroute" +
                "m=; case \"$w\" in *cable*) echo 'default dev eth0 scope link'; m='metric 4294962175' ;; esac; echo \"default via 192.0.2.1 dev wlan0 $m\"\n")      # cable: one that leads nowhere comes first
STATION = WAY % "silent" + "read -r asked; echo \"$asked\" >> $P/station\ncase \"$w\" in *unheard*) echo 502 ;; *) echo 400 ;; esac\n"      # 502: the word of the client's own proxy
PLAYED["udevadm"] = '#!/bin/sh\necho "udev $1" >> /var/play/begun\n'
PLAYED["df"] = '#!/bin/sh\n[ ! -e /var/play/free ] || { printf "x\\nx x x %s\\n" $(cat /var/play/free); exit; }\nexec /usr/bin/df "$@"\n'
# IVI Core's door, as ivi-core/Registry.cpp has it: what it has it does not add, what it has not it neither exchanges nor lets go. A refused
# one it has too. live-refuses: how often it says no; live-ends: the System UI ends just after.
LIVE = """#!/bin/sh
P=/var/play
echo "$* $([ -e /usr/share/ivx/plugins/$2/plugin.yaml ] && echo lies || echo gone) $(grep -q -e "--check ivx-$2" $P/tree 2>/dev/null && echo runs || echo before)" >> $P/live
if grep -q -x "$2" $P/core; then [ "$1" != add ]; else [ "$1" = add ]; fi || { echo "ivx-plugins: $*: not so" >&2; echo "wrong $*" >> $P/live; exit 1; }
[ "$1" = add ] || [ ! -e $P/live-keeps ] || { echo "ivx-plugins: $*: keeps a library" >&2; exit 3; }
[ "$1" != add ] || echo "$2" >> $P/core
[ "$1" != remove ] || sed -i "/^$2\$/d" $P/core
[ ! -e $P/live-ends ] || { rm $P/live-ends; echo $(($(cat $P/ivx-system-ui.service) + 1)) > $P/ivx-system-ui.service; }
[ ! -s $P/live-refuses ] || [ "$1" = remove ] || { sed -i 1d $P/live-refuses; echo "ivx-plugins: $*: refused" >&2; exit 1; }
"""
# The car's clock is played: only a sleep moves it, by what it is asked for, so no limit of the module's runs out because this machine is busy.
# One line for each sleep, as several may sleep at once; the clock then goes on by the sum of them.
PLAYED["date"] = '#!/bin/sh\n[ "$*" = +%s ] || exec /usr/bin/date "$@"\nnow=0; while read -r s; do now=$((now + s)); done < /var/play/clock; echo $now\n'
PLAYED["sleep"] = """#!/bin/sh
echo "$1" >> /var/play/clock
if [ "$1" = 2 ] && [ -e /var/asked ]; then     # APART: once the group before it has been asked for, which goes on beside it
    until [ $(grep -c check /var/asked) -gt $(grep -c apart /var/asked) ]; do /usr/bin/sleep 0.05; done
    echo apart >> /var/asked
fi
! grep -q -s flaps /usr/libexec/ivx/theia-services || systemctl restart theia-supervisor.service
exec /usr/bin/sleep 0.2
"""
# Who asks for the lock is written down before it may have to wait.
PLAYED["flock"] = '#!/bin/sh\necho "$*" >> /var/play/flock\nexec /usr/bin/flock "$@"\n'
ARTIFACT = os.environ.get("MENDER_ARTIFACT") or shutil.which("mender-artifact") or sys.exit("mender-artifact is not here: set MENDER_ARTIFACT")
CUT = "if [ -e /var/play/%s ]; then rm /var/play/%s; kill -9 -1; fi"


def rig(run="", unit_="", **com):
    """What a theia-rig brings: Theia's tree with its com, the supervisor's unit and launcher."""
    zone = {"THEIA_COM_TLS_KEY": "/security-zone/certs/key", "THEIA_COM_TLS_CERT": "/security-zone/certs/crt", "THEIA_COM_TLS_CA": "/security-zone/trust/ca", "THEIA_COM_TLS_REQUIRED": "1"}
    env = {k: v for k, v in (zone | com.get("env", {})).items() if v is not None}
    of_com = {"needs_path": com.get("needs", ["/security-zone/certs/key", "/security-zone/certs/crt"]), "env": env}
    tree = {"children": [{"type": "worker", "name": x, "restart": "permanent", "start_cmd": ["bin/" + x], **(of_com if x == "com" else {})} for x in ("com", "ucm")]}
    return [("/opt/theia/config/executor.json", json.dumps(tree, indent=2)), ("/usr/lib/systemd/system/theia-supervisor.service", "[Service]\n" + unit_),
            ("/opt/theia/bin/theia-run", '#!/bin/sh\nif [ "${THEIA_COM_INSECURE:-0}" = 1 ]; then\n    echo "theia-run: THEIA_COM_INSECURE=1: plaintext"\nfi\n' + run)]


# What a theia-rig may not do, and what is said of it
OPEN = {
    "unit": (rig(unit_="Environment=THEIA_COM_INSECURE=1"), "THEIA_COM_INSECURE is named"), "env": (rig(env={"THEIA_COM_INSECURE": "1"}), "THEIA_COM_INSECURE is named"),
    "run": (rig(run="export THEIA_COM_INSECURE=1"), "THEIA_COM_INSECURE is set"), "dropped": (rig(env={"THEIA_COM_TLS_REQUIRED": None}), "THEIA_COM_TLS_REQUIRED is not 1"),
    "zero": (rig(env={"THEIA_COM_TLS_REQUIRED": "0"}), "THEIA_COM_TLS_REQUIRED is not 1"), "runzero": (rig(run="export THEIA_COM_TLS_REQUIRED=0"), "THEIA_COM_TLS_REQUIRED is taken away"),
    "nokey": (rig(needs=["/security-zone/certs/crt"]), "com does not wait for its KEY"), "nocert": (rig(needs=["/security-zone/certs/key"]), "com does not wait for its CERT"),
    "nowait": (rig(needs=[]), "com does not wait for its KEY"), "otherkey": (rig(env={"THEIA_COM_TLS_KEY": "/etc/key"}, needs=["/etc/key", "/security-zone/certs/crt"]), "THEIA_COM_TLS_KEY is not the zone's"),
    "otherca": (rig(env={"THEIA_COM_TLS_CA": "/security-zone/../etc/ca"}), "THEIA_COM_TLS_CA is not the zone's"),
}
OF_IMAGE = ("theia-runtime", "theia-services", "theia-rig", "ivx-update-modules", "tailscale", "ivx-zone", "connman", "connman-conf")
AS_IMAGE = {"theia-runtime": "0.3.3", "theia-services": "0.3.3", "theia-rig": "1", "ivx-update-modules": "1", "tailscale": "1", "ivx-zone": "1", "connman": "1", "connman-conf": "1"}
ZONE = "/usr/libexec/ivx/ivx-zone"     # the security zone's program, which says of the certificate that is there whether it takes it
LAID = "/usr/share/mender/modules/v3/ivx-bundle"
# The packages are small, and a compressor of its own on every CPU for each of them stops the machine for everybody.
RPMBUILD = ("rpmbuild", "-bb", "--quiet", "--define", "_binary_payload w3.zstdio", "--define", "_smp_build_nthreads 1")
# A later module: it writes more into its files than this one knows, and each may have to go on with the other's.
LATER = MODULE.replace("#!/bin/sh", "#!/bin/sh\n# later", 1).replace('write mark "$now $name\\n"', 'write mark "$now $name more\\nand more\\n"').replace('former -\\n"', 'former -\\nmore x\\n"').replace(
    'former $former\\n"', 'former $former\\nmore x\\n"')


def package(out, name, version, how="good", needs="", files=(), gives="", pre=""):
    """An .rpm with one program, which says how it does, and what a package of its kind has."""
    root = out / f"src-{name}-{version}"
    texts = dict(f for f in files if isinstance(f, tuple))
    files = [f for f in files if not isinstance(f, tuple)]
    files = {f"/usr/libexec/ivx/{f}": f"{version} {how}" for f in [name]} | texts | {f: version + ("\ntitle: The " + name.removeprefix("ivx-plugin-") if f.endswith("yaml") else "") for f in files}
    for f, text in files.items():
        (root / f[1:]).parent.mkdir(parents=True, exist_ok=True)
        (root / f[1:]).write_text(text + "\n")
        if text.startswith("#!"):
            (root / f[1:]).chmod(0o755)
    spec = out / f"{name}-{version}.spec"
    cut = f"cut-{name}-{version}"
    spec.write_text(f"Name: {name}\nVersion: {version}\nRelease: r0\nSummary: x\nLicense: x\nBuildArch: noarch\n"
                    + "".join(f"Requires: {n}\n" for n in needs.split(",") if n)
                    + "".join(f"Provides: {n}\n" for n in gives.split(",") if n)
                    + ("Provides: /bin/sh\n" if name == "theia-runtime" else "")      # some package of the car has it
                    + f"%description\nx\n%install\nmkdir -p %{{buildroot}}\ncp -r {root}/. %{{buildroot}}/\n"
                    + (f"%pre\n{pre}\n" if pre else "") +
                    f"%post\n{CUT % (cut, cut)}\n" + (f"/car/systemctl restart {name}.service || true\n" if unit(name) in files else "") + "%files\n" + "\n".join(files) + "\n"
                    + ("/usr/share/ivx/plugins/" + name.removeprefix("ivx-plugin-") + "\n" if name.startswith("ivx-plugin-") and not name.endswith("-set") else ""))
    r = subprocess.run([*RPMBUILD, "--define", f"_topdir {out}/b-{name}-{version}", "--define", f"_rpmdir {out}/rpms", str(spec)],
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
    r = subprocess.run([*RPMBUILD, "--define", f"_topdir {out}/b-{name}-{version}", "--define", f"_rpmdir {out}/rpms", str(spec)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out / "rpms/noarch" / f"{name}-{version}-r0.noarch.rpm"


# ivx-vehicle-key played: its script, of which the module knows that it makes the unit's key once, and the removal that takes it away.
VEHICLE_KEY = """#!/bin/sh
[ ! -e /var/play/key-fails ] || exit 1
[ ! -e /var/play/key-absent ] || exit 0
[ ! -s /etc/ivx/vehicle-key/jwt.key ] || exit 0
mkdir -p /etc/ivx/vehicle-key && cp /shop/unit-key /etc/ivx/vehicle-key/jwt.key && echo made >> /var/play/vkey
"""


def unit(name):
    return f"/usr/lib/systemd/system/{name}.service"


def plugin(out, name, version, how="good", *more):      # version 1.x is for the shell 1
    return package(out, f"ivx-plugin-{name}", version, how, f"ivx-system-ui = {version.split('.')[0]}",
                   [f"/usr/share/ivx/plugins/{name}/plugin.yaml", f"/usr/lib/theia/tree.d/ivx-plugin-{name}.json", *more])


def order(plugin, **more):
    """A plugin's group for Theia's supervisor, as ivx-plugin's tool writes it."""
    own = f"/usr/libexec/ivx/{plugin}/{plugin}"
    change = more.pop("child", {})
    child = {"name": plugin, "type": "worker", "user": "ivx-" + plugin, "restart": "permanent", "shutdown": 1000, "memory_max_bytes": 1 << 26, "start_cmd": [own],
             "nodes": [{"name": plugin + "_plugin", "reporting": True, "tipc_type": "0xD0495301", "tipc_instance": "6"}], "env": {"THEIA_CONFIG": own + ".json", "IVX_WORDS": 'a, {b}: [c]'},
             "address_families": ["unix", "inet", "inet6", "tipc"], "logger": f"file:/var/log/ivx/ivx-{plugin}/ivx-{plugin}.log;max=1M;keep=4"}
    return json.dumps({"name": "ivx-" + plugin, "version": "0.1.0", "strategy": "one_for_one", "max_restarts": 3, "max_seconds": 5, "on_limit": "stop_group", "children": [child | change]} | more, indent=2)


def shown(out, name, version, how="good", *more, says=None, shell="1", tree=None, head="", scripts="", mode={}, link=None, twin=None, also="", package=None, alone=None, arch="noarch"):
    """A plugin as the marketplace has it, of root's and in its own places. more: (file, its text). The arguments after it make wrong ones."""
    package = package or f"ivx-plugin-{name}"
    root, own = out / f"src-{package}-{version}", f"/usr/libexec/ivx/{name}"
    files = {f"{own}/{name}": f"{version} {how}", f"/usr/share/ivx/plugins/{name}/plugin.yaml": f"name: {name}\nversion: {says or version}      # Nina says the same\ntargets: [ivx]",
             f"/usr/lib/theia/tree.d/ivx-{name}.json": tree or order(name), **dict(more)}
    if says is False:                               # it does not say what plugin it is
        del files[f"/usr/share/ivx/plugins/{name}/plugin.yaml"]
    if tree is False:                               # its process is a unit's, which a bundle brings
        del files[f"/usr/lib/theia/tree.d/ivx-{name}.json"]
    if alone:                                       # these files and no other
        files = {**alone, **dict(more)}
    if package.endswith("-set"):
        files = {f"/etc/ivx/vehicle/{name}-set.scope": f"group:ivx-{name}"}
    for f, text in files.items():
        (root / f[1:]).parent.mkdir(parents=True, exist_ok=True)
        (root / f[1:]).write_text(text + "\n")
    if twin:                                        # one file of two names: a hard link
        (root / twin[1][1:]).unlink(missing_ok=True)
        (root / twin[1][1:]).hardlink_to(root / twin[0][1:])
    if link:
        (root / link[0][1:]).symlink_to(link[1])
    # its own folders are its package's, as the recipes have it: they go with it
    mine = sorted({str(d) for f in files for d in pathlib.PurePath(f).parents if str(d).startswith((own, f"/usr/share/ivx/plugins/{name}", "/usr/lib/theia/tree.d"))})
    spec = out / f"{package}-{version}.spec"
    spec.write_text(f"Name: {package}\nVersion: {version}\nRelease: r0\nSummary: x\nLicense: x\n{'BuildArch: noarch' if arch == 'noarch' else ''}\n{'' if alone else f'Requires: ivx-system-ui = {shell}'}\n{head}\n%description\nx\n"
                    f"%install\nmkdir -p %{{buildroot}}\ncp -a {root}/. %{{buildroot}}/\n{scripts}\n%files\n%defattr(0644,root,root,0755)\n"
                    + "".join(f"%dir {d}\n" for d in mine) + "".join(f"{mode.get(f, '')} {f}\n" for f in [*files, *([link[0]] if link else []), *([twin[1]] if twin and twin[1] not in files else [])]) + also + "\n")
    r = subprocess.run([*RPMBUILD, *([] if arch == "noarch" else ["--target", arch]), "--define", f"_topdir {out}/b-{package}-{version}", "--define", f"_rpmdir {out}/rpms", str(spec)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out / "rpms" / arch / f"{package}-{version}-r0.{arch}.rpm"


def not_only_its_own():
    """What a plugin "extra" may not have: {case: (the arguments of `shown`, what is said of it)}"""
    folders, own, tree = "/usr/lib/tmpfiles.d/ivx-plugin-extra.conf", "/usr/libexec/ivx/extra/extra", lambda **k: {"tree": order("extra", **k)}
    f = lambda path, text="x", **k: ({"more": [(path, text)], **k}, path)  # noqa: E731
    line = lambda text: ({"more": [(folders, text)]}, "the folder line " + text)  # noqa: E731
    return {
        "unit": f("/usr/lib/systemd/system/extra.service"), "timer": f("/usr/lib/systemd/system/extra.timer"), "path": f("/usr/lib/systemd/system/extra.path"), "etcunit": f("/etc/systemd/system/extra.service"),
        "udev": f("/usr/lib/udev/rules.d/90-extra.rules"), "sudoers": f("/etc/sudoers.d/extra"), "polkit": f("/usr/share/polkit-1/rules.d/extra.rules"), "bin": f("/usr/bin/extra"),
        "google": f("/usr/libexec/ivx/google/extra"), "beside": f("/usr/libexec/ivx/extra-more"), "othertree": f("/usr/lib/theia/tree.d/ivx-other.json"), "otherfolders": f("/usr/lib/tmpfiles.d/extra.conf"),
        "otherplugin": f("/usr/share/ivx/plugins/other/plugin.yaml"), "otherscope": f("/etc/ivx/vehicle/other.scope"), "ownscope": f("/etc/ivx/vehicle/extra.scope"), "token": f("/etc/ivx/vehicle/extra.token"), "zone": f("/security-zone/trust/x"),
        "setuid": ({"mode": {own: "%attr(4755,root,root)"}}, own + " (-rwsr-xr-x)"), "setgid": ({"mode": {own: "%attr(2755,root,root)"}}, own + " (-rwxr-sr-x)"),
        "anyones": ({"mode": {own: "%attr(0777,root,root)"}}, own + " (-rwxrwxrwx)"), "groups": ({"mode": {own: "%attr(0775,root,root)"}}, own + " (-rwxrwxr-x)"),
        "theias": ({"mode": {own: "%attr(0755,theia,theia)"}}, own + " (theia:theia="), "caps": ({"mode": {own: "%attr(0755,root,root) %caps(cap_net_admin=ep)"}}, "cap_net_admin=ep"),
        "device": ({"also": "%dev(c,1,3) %attr(0644,root,root) " + own + "-null"}, own + "-null (crw"),
        "link": ({"link": (own + "-more", "/etc/shadow")}, own + "-more (lrwx"),
        **{s: ({"scripts": f"%{s}\ntrue"}, "a script") for s in ("pre", "post", "preun", "postun", "pretrans", "posttrans", "verifyscript")},
        "trigger": ({"scripts": "%triggerin -- ivx-system-ui\ntrue"}, "a script"), "filetrigger": ({"scripts": "%filetriggerin -- /usr/bin\ntrue"}, "a script"), "transfiletrigger": ({"scripts": "%transfiletriggerin -- /usr/bin\ntrue"}, "a script"),
        "obsoletes": ({"head": "Obsoletes: nina-car-core"}, "a word against nina-car-core"), "conflicts": ({"head": "Conflicts: nina-car-core"}, "a word against nina-car-core"),
        "provides": ({"head": "Provides: nina-car-core = 9"}, "the word nina-car-core"), "library": ({"head": "Provides: libcar.so.1()(64bit)"}, "libcar.so.1()(64bit), which is of nina-car-core"),
        "user": ({"head": "Provides: user(evil) = dSBldmlsIDAgIi0i"}, "the word user(evil)"), "group": ({"head": "Provides: group(evil)"}, "the word group(evil)"), "word": ({"head": "Provides: anything"}, "the word anything"),
        "twin": ({**tree(child={"user": "root"}), "twin": ("/usr/lib/theia/tree.d/ivx-extra.json", own + "-z")}, "ivx-extra.json, which cannot be read"),
        "folderlink": line("L+ /etc/shadow - - - - /x"), "folderwrite": line("w /etc/passwd - - - - x"), "folderelsewhere": line("d /etc/extra 0750 theia theia -"), "folderopen": line("d /var/lib/ivx-plugin-state/extra 0777 ivx-extra ivx-extra -"),
        "folderoftheia": line("d /var/lib/ivx-plugin-state/extra 0750 theia theia -"), "folderofroot": line("d /var/lib/ivx-plugin-state/extra 0750 root root -"), "folderother": line("d /var/lib/ivx-plugin-state/radio 0750 ivx-extra ivx-extra -"), "folderbelow": line("d /var/lib/ivx-plugin-state/extra/../../x 0750 ivx-extra ivx-extra -"),
        "shell": (tree(child={"start_cmd": ["/bin/sh", "-c", "x"]}), "the program /bin/sh"), "otherprogram": (tree(child={"start_cmd": ["/usr/libexec/ivx/radio/radio"]}), "the program /usr/libexec/ivx/radio/radio"),
        "dots": (tree(child={"start_cmd": ["/usr/libexec/ivx/extra/../radio/radio"]}), "the program /usr/libexec/ivx/extra/.."), "oneword": (tree(child={"start_cmd": "/bin/sh"}), "the program"),
        "packets": (tree(child={"address_families": ["unix", "packet"]}), "the address family packet"), "families": (tree(child={"address_families": "unix"}), "its group: address_families"),
        "netlink": (tree(child={"address_families": ["unix", "netlink"]}), "the address family netlink, which its manifest does not say"),
        "familymap": (tree(child={"address_families": {"unix": ["unix"]}}), "its group: address_families"),
        **{"log" + k: (tree(child={"logger": v}), "its group: the logger") for k, v in {
            "other": "file:/var/log/ivx/ivx-radio/ivx-radio.log;max=1M;keep=4", "above": "file:/var/log/ivx/ivx-extra/ivx-extra.log/../../x;max=1M;keep=4", "endless": "file:/var/log/ivx/ivx-extra/ivx-extra.log",
            "zero": "file:/var/log/ivx/ivx-extra/ivx-extra.log;max=0M;keep=4", "huge": "file:/var/log/ivx/ivx-extra/ivx-extra.log;max=1G;keep=4", "seventeen": "file:/var/log/ivx/ivx-extra/ivx-extra.log;max=17M;keep=4", "five": "file:/var/log/ivx/ivx-extra/ivx-extra.log;max=1M;keep=5", "nokeep": "file:/var/log/ivx/ivx-extra/ivx-extra.log;max=1M", "twice": "file:/var/log/ivx/ivx-extra/ivx-extra.log;max=1M;keep=4;max=0", "list": ["x"]}.items()},
        "logfolder": line("d /var/log/ivx/ivx-radio 2750 ivx-extra theia -"), "logfolderopen": line("d /var/log/ivx/ivx-extra 2777 ivx-extra theia -"), "logfolderabove": line("d /var/log/ivx 2750 ivx-extra theia -"),
        "cpu": (tree(child={"nodes": [{"name": "x", "cpus": [0]}]}), "its group: cpus"), "sched": (tree(child={"nodes": [{"name": "x", "sched": "fifo", "sched_prio": 99}]}), "its group: sched"),
        "asroot": (tree(child={"user": "root"}), "its group: the user"), "astheia": (tree(child={"user": "theia"}), "its group: the user"), "asother": (tree(child={"user": "ivx-radio"}), "its group: the user"), "asnobody": ({"tree": order("extra").replace('"user": "ivx-extra",', "")}, "its group: a program without its user"), "preload": (tree(child={"env": {"LD_PRELOAD": "/x"}}), "its group: LD_PRELOAD"), "supervisor": (tree(child={"type": "supervisor"}), "its group: the type"),
        "groupname": (tree(name="ivx-radio"), "its group: the name"), "escaped": ({"tree": order("extra").replace("start_cmd", "start\\u005fcmd")}, "its group: a \\"),
        "noprogram": ({"tree": '{"name": "ivx-extra", "children": []}'}, "no name or no program"), "package": ({"package": "extra"}, "the package extra"), "system": ({"package": "ivx-extra-system"}, "the package ivx-extra-system"), "set": ({"package": "ivx-plugin-extra-set"}, "the package ivx-plugin-extra-set")}


ADA = "/usr/share/ivx/plugins/persona-ada"


def ada(version, manifest="kind: persona      # she stands in"):
    """The files of somebody who stands in for Nina."""
    return {ADA + "/plugin.yaml": f"name: persona-ada\nversion: {version}\n{manifest}\nprovides: {{persona: ada}}", ADA + "/persona.md": "Calm.", ADA + "/face/neutral.webp": "x"}


def not_a_persons():
    """What the package of a person "ada" may not have: {case: (the arguments of `shown`, what is said of it)}"""
    f = lambda path, text="x": ({"more": [(path, text)]}, path)  # noqa: E731
    says = lambda word: ({"alone": ada("1.1.0", "kind: persona\n" + word)}, word.split(":")[0] + " in its manifest")  # noqa: E731
    return {
        "program": f("/usr/libexec/ivx/persona-ada/ada"), "tree": f("/usr/lib/theia/tree.d/ivx-persona-ada.json", order("persona-ada")), "folders": f("/usr/lib/tmpfiles.d/ivx-plugin-persona-ada.conf", "# x"),
        "other": f("/usr/share/ivx/plugins/persona-bob/persona.md"), "image": f("/usr/share/nina/personas/ada/persona.md"), "scope": f("/etc/ivx/vehicle/persona-ada.scope"),
        "runs": ({"mode": {ADA + "/persona.md": "%attr(0755,root,root)"}}, "persona.md, which can be run"), "link": ({"link": (ADA + "/more", "/etc/shadow")}, ADA + "/more (lrwx"),
        "script": ({"scripts": "%post\ntrue"}, "a script"), "big": ({"more": [(ADA + "/face/smile.webp", "x" * (8 << 20))]}, "more than 8 MiB"),
        "kind": ({"alone": ada("1.1.0", "category: persons")}, "a manifest that is no person's"),
        **{k: says(k + ": x") for k in ("view", "system", "module", "process", "hosts", "settings", "skill", "served_by", "brings")}}


class Shop:
    """The packages and bundles of all cases, made once."""

    def __init__(self, out):
        self.out = out
        for d in (out, *(out / k for k in ("wider", "core", *WRONG))):
            (d / "rpms/noarch").mkdir(parents=True)      # or two rpmbuilds make it at once, and one fails
        jobs = {}
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            for v, ui, core, radio in (
                    ("1", "good", "good", "good"), ("2", "good", "good", "good"), ("3", "good", "good", "bad"), ("4", "dark", "good", "good"),
                    ("5", "good", "flaps", "good"), ("6", "good", "bad", "good"), ("7", "late", "good", "good"), ("8", "good", "dies", "good"), ("9", "good", "failed", "good"), ("10", "good", "good", "falls")):
                jobs["ui" + v] = pool.submit(package, out, "ivx-system-ui", v, ui, "", [unit("ivx-system-ui")])
                jobs["core" + v] = pool.submit(package, out, "nina-car-core", v, core, "", [unit("nina-car-core")], "libcar.so.1()(64bit)")
                jobs["radio" + v] = pool.submit(plugin, out, "radio", v, radio)
                jobs["set" + v] = pool.submit(package, out, "ivx-plugin-radio-set", v, "good", "ivx-plugin-radio", [("/etc/ivx/vehicle/radio-set.scope", "group:ivx-radio\nactuate:Vehicle.Cabin.Radio.A")])
                jobs["news" + v] = pool.submit(plugin, out, "news", v, "good", ("/etc/ivx/vehicle/news.scope", RIGHTS.replace(" ", "\n")))
            jobs["vkey"] = pool.submit(package, out, "ivx-vehicle-key", "1", "good", "", [("/usr/libexec/ivx/vehicle-key", VEHICLE_KEY), unit("ivx-vehicle-key")],
                                       pre="true\n%preun\n[ $1 != 0 ] || rm -rf /etc/ivx/vehicle-key")
            # A program that Theia starts only when a path is there: it is not there; it is there; a second program beside it waits for none.
            for v, *needs in (("2.1", "/dev/ivx-none"), ("2.2", ["/dev/null"]), ("2.3", "/dev/ivx-none", None), ("2.4", ["/dev/null", "/dev/ivx-none"])):
                waiting = json.dumps({"name": "ivx-plugin-radio", "children": [{"name": f"c{i}", "type": "worker", **({"needs_path": n} if n else {})} for i, n in enumerate(needs)]})
                jobs["radio" + v] = pool.submit(package, out, "ivx-plugin-radio", v, "bad", "ivx-system-ui = 2",
                                                ["/usr/share/ivx/plugins/radio/plugin.yaml", ("/usr/lib/theia/tree.d/ivx-plugin-radio.json", waiting)])
            # A plugin whose process is no child of Theia's: its unit is a package beside it, which only a bundle brings.
            jobs["own"] = pool.submit(shown, out, "own", "1.0.0", tree=False)
            jobs["audiod"] = pool.submit(package, out, "ivx-audiod", "1", "good", "", [unit("ivx-audiod")])
            jobs["asked"] = pool.submit(package, out, "ivx-asked", "1", "bad", "", [unit("ivx-asked")])
            jobs["ownunit"] = pool.submit(package, out, "ivx-own-unit", "1", "good", "ivx-plugin-own", [unit("ivx-plugin-own"), unit("ivx-plugin-own").replace(".service", ".path")])
            jobs["maps3"] = pool.submit(plugin, out, "maps", "3", "good", FOLDER)
            jobs["maps2"] = pool.submit(plugin, out, "maps", "2", "good", FOLDER, *WAITS)
            for k, scope in {"wider": WIDER, **WRONG}.items():
                jobs["news" + k] = pool.submit(plugin, out / k, "news", "2", "good", ("/etc/ivx/vehicle/news.scope", scope))
            jobs["domains"] = pool.submit(package, out, "ivx-vehicle-domains", "2", "good", "", [("/usr/share/ivx/vehicle-domains", DOMAINS + "sets Vehicle.Cabin.Newspaper news")])
            jobs["strayset"] = pool.submit(package, out / "core", "ivx-plugin-radio-set", "2", "good", "", [("/etc/ivx/vehicle/radio-set.scope", "actuate:Vehicle.Cabin.Radio.A")])
            for k, name, scope in (("sys", "ivx-radio-system", "radio"), ("sysset", "ivx-radio-system-set", "radio-set"), ("othersys", "ivx-news-system", "radio-set")):
                jobs[k] = pool.submit(package, out, name, "1", "good", "", [(f"/etc/ivx/vehicle/{scope}.scope", f"group:ivx-{name.split('-')[1]}\nactuate:Vehicle.Cabin.Radio." + ("B" if scope == "radio" else "A")), *([unit(name)] if k == "sys" else [])])
            for k, name, scope in (("day", "nina-day", "provide:Vehicle.Cabin.Day"), ("daywide", "nina-day", "provide:Vehicle.Cabin.Wide.*"), ("dayelse", "nina-day", "provide:Vehicle.Cabin.News.A"),
                                   ("dayabove", "nina-day", "provide:Vehicle.Cabin"), ("dayother", "nina-night", "provide:Vehicle.Cabin.Day")):
                jobs[k] = pool.submit(package, out / k, name, "1", "good", "", [unit(name), ("/etc/ivx/vehicle/day.scope", scope)])
            # Her helper that says day or night: the one program that is no plugin and brings its group itself. The others only name that group.
            made = "/car/useradd nina-daynight"
            for k, name, file, scope, pre in (("dn", "nina-car-daynight", "nina-daynight", "provide:Vehicle.Cabin.DayNight", made),
                                              ("dnunmade", "nina-car-daynight", "nina-daynight", "provide:Vehicle.Cabin.DayNight", ""),
                                              ("dnfile", "nina-car-daynight", "nina-more", "provide:Vehicle.Cabin.DayNight", made),
                                              ("dnother", "nina-other", "nina-daynight", "provide:Vehicle.Cabin.DayNight.A", made)):
                jobs[k] = pool.submit(package, out / k, name, "1", "good", "", [unit(name), (f"/etc/ivx/vehicle/{file}.scope", f"group:nina-daynight\n{scope}")], "", pre)
            jobs["corescope"] = pool.submit(package, out / "core", "nina-car-core", "2", "good", "", [unit("nina-car-core"), ("/etc/ivx/vehicle/core.scope", "actuate:Vehicle.Cabin.News.A")])
            for p, v in AS_IMAGE.items():
                more = [unit("tailscaled")] if p == "tailscale" else [unit("connman")] if p == "connman" else [(LAID, MODULE)] if p == "ivx-update-modules" else rig() if p == "theia-rig" else ()
                jobs["image-" + p] = pool.submit(package, out, p, v, "good", "", more)
            for p in ("theia-runtime", "theia-services"):
                jobs[p + "-new"] = pool.submit(package, out, p, "0.4.0")
            for k, how in (("bad", "bad"), ("flaps", "flaps")):
                (out / ("five" + k) / "rpms/noarch").mkdir(parents=True)
                jobs["theia-services-" + k] = pool.submit(package, out / ("five" + k), "theia-services", "0.4.0", how)
            for v, how in (("2", "good"), ("3", "bad")):
                jobs["tailscale" + v] = pool.submit(package, out, "tailscale", v, how, "", [unit("tailscaled")])
                jobs["zone" + v] = pool.submit(package, out, "ivx-zone", v, how, "", [(ZONE, f"{v} {how}\n[ $1 = theia-look ] && echo {v} looks && {'true' if how == 'good' else 'false'}")])
            # connman: what it leaves of the way out. lost: nothing at all; noroute: no default route; unheard: the station does not answer; later: both after a while
            for v, how in (("2", "good"), ("3", "bad"), ("4", "noroute"), ("5", "unheard"), ("6", "later"), ("7", "silent"), ("8", "falls"), ("9", "cable")):
                jobs["connman" + v] = pool.submit(package, out, "connman", v, how, "", [unit("connman")])
            jobs["connmanconf2"] = pool.submit(package, out, "connman-conf", "2", "good", "", [])
            for k, files in {"new": rig(run="# new"), **{k: f for k, (f, _) in OPEN.items()}}.items():
                (out / ("rig" + k) / "rpms/noarch").mkdir(parents=True)
                jobs["rig" + k] = pool.submit(package, out / ("rig" + k), "theia-rig", "2", "good", "", files)
            pre = CUT % ("cut-before-module", "cut-before-module")
            for v, text in (("2", LATER), ("3", "#!/bin/sh\nexit 1"), ("4", "#!/bin/sh\nif then"), ("5", LATER.replace('former name _ < "$2"', 'name former _ < "$2"'))):
                jobs["module" + v] = pool.submit(package, out, "ivx-update-modules", v, "good", "", [(LAID, text)], pre=pre)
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
        self.bundle("heard", "ui1", "core1", "radio1", "news1", "audiod", "cfgemu1")
        for v in ("2.1", "2.2", "2.3", "2.4"):
            self.bundle("waits" + v, "ui2", "core2", "radio" + v, "news2")
        self.bundle("falls", *(p + "10" for p in ("ui", "core", "radio", "news")))
        self.bundle("more", "ui2", "core2", "radio2", "news2", "maps2")
        self.bundle("morebad", "ui3", "core3", "radio3", "news3", "maps3")
        self.bundle("less", "ui2", "core2", "news2")
        self.bundle("vkey", "ui2", "core2", "radio2", "news2", "vkey")
        self.bundle("vkeywider", "ui2", "core2", "radio2", "newswider", "vkey")
        self.bundle("lessbad", "ui4", "core4", "news4")
        self.bundle("alone", "ui2")
        self.bundle("bare", "ui1")
        self.bundle("mixed", "ui2", "core2", "radio1", "news2")
        for k in ("wider", *WRONG):
            self.bundle(k, "ui2", "core2", "radio2", "news" + k)
        self.bundle("dnless", "ui2", "core2", "radio2", "news2", gone=["nina-car-daynight"])
        self.bundle("nonews", "ui2", "core2", "radio2")
        self.bundle("domains", "ui2", "core2", "radio2", "newsnobodys", "domains")
        self.bundle("set", "ui2", "core2", "radio2", "news2", "set2")
        self.bundle("strayset", "ui2", "core2", "radio2", "news2", "strayset")
        self.bundle("corescope", "ui2", "corescope", "radio2", "news2")
        for k in ("day", "daywide", "dayelse", "dayabove", "dayother", "dn", "dnunmade", "dnfile", "dnother"):
            self.bundle(k, "ui2", "core2", "radio2", "news2", k)
        for a in (["genrsa", "-out", "key", "2048"], ["rsa", "-in", "key", "-pubout", "-out", "public"], ["genrsa", "-out", "unit-key", "2048"], ["rsa", "-in", "unit-key", "-pubout", "-out", "unit-public"]):
            subprocess.run(["openssl", *a], cwd=out, check=True, capture_output=True)
        one = ("ui1", "core1", "radio1")
        self.bundle("part", *one, "news1.1", start="1")
        self.bundle("part2", *one, "news1.2", start="part")
        self.bundle("partbad", "ui1", "core1", "radio1.1", "news1.1", start="1")
        self.bundle("partless", "ui1", "core1", "news1", start="1", gone=["ivx-plugin-radio"])
        self.bundle("partmore", *one, "news1", "lib1", start="1")
        self.bundle("libs", *one, "news1", "lib1", "lib2")
        self.bundle("asked", "ui2", "core2", "radio2", "news2", "asked")
        self.bundle("own", *one, "news1", "own", "ownunit")
        self.bundle("chessless", *(p + "2" for p in ("ui", "core", "radio", "news")), gone=["ivx-plugin-chess"])
        self.bundle("ownless", *one, "news1", start="own", gone=["ivx-plugin-own", "ivx-own-unit"])
        self.bundle("system", *one, "news1", "sys", "sysset")
        self.bundle("othersystem", *one, "news1", "othersys")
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
        both = ("theia-runtime-new", "theia-services-new")
        self.bundle("theia", *two, *both, theia="0.4.0")
        self.bundle("theiaagain", *(p + "7" for p in ("ui", "core", "radio", "news")), *both, theia="0.4.0")
        self.bundle("theialess", *(p + "7" for p in ("ui", "core", "radio", "news")), theia="0.4.0", gone=["theia-runtime", "theia-services"])      # not even by name
        self.bundle("theiawrong", *two, *both)
        for k in ("bad", "flaps"):
            self.bundle("theia" + k, *two, "theia-runtime-new", "theia-services-" + k, theia="0.4.0")
        for k in ("new", *OPEN):
            self.bundle("rig" + k, *two, "rig" + k)
        for v in "23":
            self.bundle("net" + v, *two, "tailscale" + v)
            self.bundle("safe" + v, *two, "zone" + v)
        self.bundle("safe1", *two, "image-ivx-zone")
        for v in "23456789":
            self.bundle("way" + v, *two, "connman" + v)
        self.bundle("wayset", *two, "connmanconf2")
        self.bundle("wayas", *two, "image-connman")
        for v in "2345":
            self.bundle("module" + v, *two, "module" + v)
        self.bundle("moduleback", *(p + "7" for p in ("ui", "core", "radio", "news")), "image-ivx-update-modules")
        self.bundle("confonly", *two, "cfgemu2", start="conf")
        for k in ("pi4", "badzone", "other", "script", "program", "outside", "link"):
            self.bundle("conf" + k, *two, "cfg" + k)
        self.bundle("confothergone", *two, "cfgother", start="conf", gone=["ivx-config-emu"])

        self.single()

    def single(self):
        """Artifacts of one plugin."""
        o = self.out
        for d in ("one", "trust", "liar", "lone"):
            (o / d / "rpms/noarch").mkdir(parents=True)
        for k in ("release", "spare", "stranger"):
            subprocess.run(["openssl", "genrsa", "-out", o / f"{k}.key", "3072"], check=True, capture_output=True)
        for k in ("release", "spare"):
            subprocess.run(["openssl", "rsa", "-in", o / f"{k}.key", "-pubout", "-out", o / f"trust/{k}.pem"], check=True, capture_output=True)
        scope = "/etc/ivx/vehicle/%s.scope"
        chess = {v: shown(o, "chess", v, "good", ("/usr/lib/tmpfiles.d/ivx-plugin-chess.conf", "# x\nd /run/ivx-plugins 0755 root root -\nd /run/ivx-plugins/chess 0700 ivx-chess ivx-chess -\nd /var/log/ivx/ivx-chess 2750 ivx-chess theia -\nd /var/lib/ivx-plugin-state 0755 root root -\nd /var/lib/ivx-plugin-state/chess 0750 ivx-chess ivx-chess -"),
                          ("/usr/share/ivx/plugins/chess/view/Card.qml", "x")) for v in ("1.1.0", "1.2.0")}
        for v, f in chess.items():
            self.artifact("chess" + v, "chess", v, f)
        # Its rights on the vehicle come by a bundle alone, and each side has them as one word (meta-ivx, ivx-plugin-interface.bbclass)
        for v, more in (("1", ""), ("2", "\nread:Vehicle.Width")):
            self.rpm["chessrights" + v] = package(o, "ivx-chess-system", v, files=[(scope % "chess", "group:ivx-chess\nread:Vehicle.Speed" + more)], gives=f"ivx-plugin-rights(chess.{v * 16})")
            self.bundle("rights" + v, "ui1", "core1", "radio1", "news1", "chessrights" + v)
        self.bundle("rightskept", "ui1", "core1", "radio1", "news1", "chessrights1", "lib1", "lib2")
        for file, v, word in (("same", "1.1.0", "chess." + "1" * 16), ("more", "1.2.0", "chess." + "2" * 16), ("others", "1.3.0", "news." + "1" * 16)):
            (o / "rights" / file / "rpms/noarch").mkdir(parents=True)
            self.artifact("rights-" + file, "chess", v, shown(o / "rights" / file, "chess", v, head=f"Requires: ivx-plugin-rights({word})"))
        for name in ("zone", "update", "a" * 28):       # names that are another's in the car, and one that is too long for a user
            self.artifact(name, name, "1.0.0", shown(o / "one", name, "1.0.0"))
        for v in ("1.0.0", "1.1.0"):                    # one that names no log, as the marketplace has them
            self.artifact("quiet" + v, "quiet", v, shown(o / "one", "quiet", v, tree=order("quiet", child={"logger": None}).replace(',\n      "logger": null', "")))
        self.artifact("chessbad", "chess", "1.3.0", shown(o / "one", "chess", "1.3.0", "bad"))
        for v, roles in (("1.0.0", "Music"), ("1.1.0", "Music"), ("1.2.0", "Music, Call")):      # one with sound
            self.artifact("loud" + v, "loud", v, shown(o / "one", "loud", v, "good", ("/usr/share/ivx/plugins/loud/plugin.yaml", f"name: loud\nversion: {v}\naudio: {{roles: [{roles}]}}")))
        # Bundles with the person's plugin in them already, an older one and a newer; one whose News belongs to the car
        for v, f in chess.items():
            self.rpm["chess" + v] = f
            self.bundle("chess" + v, "ui1", "core1", "radio1", "news1", "lib1", "lib2", "chess" + v)
        self.rpm["newsown"] = package(o / "liar", "ivx-plugin-news", "3", "good", "", [("/usr/share/ivx/plugins/news/plugin.yaml", "name: news\nversion: 3.0.0\nremovable: false"), "/usr/lib/theia/tree.d/ivx-plugin-news.json"])
        self.bundle("newsown", "ui1", "core1", "radio1", "newsown")
        self.bundle("libs+3", "ui1", "core1", "radio1", "news1", "lib1", "lib2")
        self.bundle("libs2", "ui2", "core2", "radio2", "news2", "lib1", "lib2")
        # The person's file has the name of a file of the bundle's own: neither may be lost
        clash = o / "liar" / "clash" / "lib2.rpm"
        clash.parent.mkdir()
        shutil.copy(chess["1.1.0"], clash)
        self.artifact("clash", "chess", "1.1.0", clash)
        self.artifact("lone", "chess", "1.1.0", shown(o / "lone", "chess", "1.1.0", "lone"))
        self.artifact("radio", "radio", "1.1.0", shown(o / "one", "radio", "1.1.0"))
        self.artifact("news", "news", "1.1.0", shown(o / "one", "news", "1.1.0"))
        self.artifact("wide", "news", "1.2.0", shown(o / "one", "news", "1.2.0", "good", (scope % "news", WRONG["others"])))
        self.artifact("dngroup", "news", "1.3.0", shown(o / "one", "news", "1.3.0", "good", (scope % "news", WRONG["dngroup"])))
        self.artifact("elsewhere", "go", "1.1.0", shown(o / "one", "go", "1.1.0", shell="2"))
        self.artifact("bad2", "go", "1.2.0", shown(o / "one", "go", "1.2.0", "bad", shell="2"))
        for v, how in (("1.1.0", "good"), ("1.2.0", "good"), ("1.3.0", "dies")):
            self.artifact("own" + v, "own", v, shown(o / "one", "own", v, how, tree=False))
        self.artifact("fails2", "go", "1.3.0", shown(o / "one", "go", "1.3.0", shell="2"))
        self.wrong = not_only_its_own()
        for case, (k, _) in self.wrong.items():
            (o / "extra" / case / "rpms/noarch").mkdir(parents=True)
            self.artifact("extra-" + case, "extra", "1.1.0", shown(o / "extra" / case, "extra", "1.1.0", "good", *k.get("more", ()), **{x: y for x, y in k.items() if x != "more"}))
        (o / "extra/another/rpms/noarch").mkdir(parents=True)
        package(o / "extra/another", "another", "1", files=[("/usr/libexec/ivx/extra/lib/of-another", "1.1.0")])
        (o / "extra/taken/rpms/noarch").mkdir(parents=True)
        self.artifact("extra-taken", "extra", "1.1.0", shown(o / "extra/taken", "extra", "1.1.0", "good", ("/usr/libexec/ivx/extra/lib/of-another", "x")))
        for k, log in (("netlinkkey", "1M;keep=4"), ("most", "16M;keep=4")):         # with the word in its manifest, and so in what its package asks for
            (o / "extra" / k / "rpms/noarch").mkdir(parents=True)
            self.artifact("extra-" + k, "extra", "1.1.0", shown(o / "extra" / k, "extra", "1.1.0", "good", head="Requires: ivx-plugin-key(system.address_families)" if k == "netlinkkey" else "",
                          tree=order("extra", child={"address_families": ["unix", "netlink"] if k == "netlinkkey" else ["unix"], "logger": "file:/var/log/ivx/ivx-extra/ivx-extra.log;max=" + log})))
        for v in ("1.0.0", "1.1.0"):
            self.artifact("ada" + v, "persona-ada", v, shown(o / "one", "persona-ada", v, alone=ada(v)))
        self.artifact("persona-" + "a" * 28, "persona-" + "a" * 28, "1.0.0", shown(o / "one", "persona-" + "a" * 28, "1.0.0", alone={f"/usr/share/ivx/plugins/persona-{'a' * 28}/plugin.yaml": f"name: persona-{'a' * 28}\nversion: 1.0.0\nkind: persona"}))
        self.nobodys = not_a_persons()
        for case, (k, _) in self.nobodys.items():
            (o / "ada" / case / "rpms/noarch").mkdir(parents=True)
            self.artifact("ada-" + case, "persona-ada", "1.1.0", shown(o / "ada" / case, "persona-ada", "1.1.0", "good", *k.get("more", ()), **{"alone": ada("1.1.0"), **{x: y for x, y in k.items() if x != "more"}}))
        self.artifact("qtother", "chess", "1.1.0", chess["1.1.0"], qt="6.13.0")
        self.artifact("qtunsaid", "chess", "1.1.0", chess["1.1.0"], qt=None)
        (o / "one/rpms/aarch64").mkdir(parents=True)
        self.artifact("machine", "chess", "1.1.0", shown(o / "one", "chess", "1.1.0", arch="aarch64"))
        self.artifact("chess1.10.0", "chess", "1.10.0", shown(o / "one", "chess", "1.10.0"))
        self.artifact("liar", "chess", "1.1.0", shown(o / "liar", "chess", "1.1.0", says="9.0.0"))
        self.artifact("notits", "chess", "1.1.0", shown(o / "beside", "chess", "1.1.0", says=False))
        self.artifact("cars", "core", "1.1.0", self.rpm["core2"])
        good = chess["1.1.0"]
        self.artifact("stranger", "chess", "1.1.0", good, key="stranger")
        self.artifact("sparekey", "chess", "1.1.0", good, key="spare")
        self.artifact("unsigned", "chess", "1.1.0", good, key=None)
        self.artifact("kind", "chess", "1.1.0", good, kind="ivx-bundle")
        self.artifact("title", "chess", "1.1.0", good, title="ivx-plugin-chess-1.2.0")
        self.artifact("called", "chess", "1.1.0", good, title="bundle-9")
        self.artifact("sum", "chess", "1.1.0", good, edit=lambda t: t.replace(hashlib.sha256(good.read_bytes()).hexdigest(), "0" * 64))
        self.artifact("line", "chess", "1.1.0", good, edit=lambda t: t + "own added chess 1.1.0\n")
        self.artifact("two", "chess", "1.1.0", good, edit=lambda t: t + "plugin radio 1.1.0\n")
        self.artifact("more", "chess", "1.1.0", good, more={"else": "x"})
        spoiled = bytearray((o / "single/chess1.1.0.mender").read_bytes())
        spoiled[len(spoiled) // 2] ^= 1
        (o / "single/spoiled.mender").write_bytes(spoiled)

    def write(self, file, key, title, kind, files, meta=None):
        d = self.out / "single" / file
        d.mkdir(parents=True)
        for f, text in files.items():
            (d / f).write_bytes(text if isinstance(text, bytes) else text.encode())
        if meta:
            pathlib.Path(f"{d}.meta").write_text(json.dumps(meta))
        subprocess.run([ARTIFACT, "write", "module-image", "-T", kind, "-n", title, "-t", "ivx-emu", "-o", f"{d}.mender", *(["-m", f"{d}.meta"] if meta else []), *(["-k", self.out / f"{key}.key"] if key else []),
                        *(x for f in files for x in ("-f", d / f))], check=True, capture_output=True)

    def artifact(self, file, name, version, *rpms, key="release", title=None, kind="ivx-plugin", edit=str, more={}, qt="6.12.0"):
        text = f"plugin {name} {version}\n"
        for f in rpms:
            is_ = subprocess.run(["rpm", "-qp", "--qf", "%{NAME} %{VERSION}-%{RELEASE}", f], check=True, capture_output=True, text=True).stdout
            text += f"package {is_} {hashlib.sha256(f.read_bytes()).hexdigest()} {f.name}\n"
        self.write(file, key, title or f"ivx-plugin-{name}-{version}", kind, {"bundle": edit(text), **{f.name: f.read_bytes() for f in rpms}, **more},
                   {"machine": "any"} if name.startswith("persona-") else {"machine": "x86_64", **({"qt": qt} if qt else {})})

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
        if gone and not start:
            with (d / "bundle").open("a") as f:
                f.writelines(f"gone {p}\n" for p in gone)
        return d


class Car:
    """The part of a car that the module sees, as an image with bundle 1 leaves it."""

    def __init__(self, shop, module, at, own_bundle=True):
        self.shop, self.at, self.said = shop, at, ""
        for d in ("opt/theia/releases", "opt/theia/config", "modules", "share-ivx/image-packages", "libexec/ivx", "share-ivx/plugins", "sound", "theia/tree.d", "tmpfiles.d", "rules.d", "system", "var/play", "var/lib/ivx/bundles", "var/lib/ivx/plugins",
                  "var/lib/ivx-plugin-state/radio", "var/root", "bin", "etc/vehicle", "kuksa"):
            (at / d).mkdir(parents=True)
        for folder in ("etc", "etc/vehicle"):
            (at / folder).chmod(0o755)
        for name, text in {**PLAYED, "ivx-bundle": module}.items():
            (at / "bin" / name).write_text(text)
            (at / "bin" / name).chmod(0o755)
        (at / "var/lib/ivx-plugin-state/radio/station").write_text("one\n")
        (at / "var/play/car").write_text("PARKED\n")
        (at / "var/play/clock").write_text(f"{int(time.time())}\n")
        (at / "group").write_text("root:x:0:\ntheia:x:0:\nivx-update:x:916:\n")
        (at / "passwd").write_text("root:x:0:0:root:/var/root:/bin/sh\nivx-zone:x:912:912:IVX security zone:/security-zone:/sbin/nologin\n")
        (at / "share-ivx/vehicle-domains").write_text(DOMAINS)
        shutil.copy(shop.out / "key", at / "kuksa/jwt.key")
        shutil.copytree(shop.out / "trust", at / "trust")
        (at / "var/lib/mender").mkdir(parents=True)
        (at / "var/lib/mender/device_type").write_text("device_type=ivx-emu\n")
        (at / "libexec/ivx/ivx-target-apply").write_text(APPLY)
        (at / "libexec/ivx/ivx-target-apply").chmod(0o755)
        (at / "libexec/ivx-update").mkdir()
        (at / "libexec/ivx-update/station").write_text(STATION)
        (at / "libexec/ivx-update/station").chmod(0o755)
        (at / "opt/theia/releases/runtime-0.3.3").symlink_to("/opt/theia")
        (at / "opt/theia/current").symlink_to("releases/runtime-0.3.3")
        for p in OF_IMAGE:
            shutil.copy(shop.rpm["image-" + p], at / f"share-ivx/image-packages/{p}.rpm")
        self.sh("rpm -U --nodeps /usr/share/ivx/image-packages/*.rpm /shop/rpms/noarch/qtbase-6.12.0-r0.noarch.rpm /shop/bundles/1/*.rpm")
        (at / "modules/ivx-bundle").write_text(module)
        self.sh("systemctl restart ivx-system-ui.service nina-car-core.service; systemctl restart theia-supervisor.service")
        assert self.has() == all_of("1"), "the played car was not made: " + self.said
        (at / "etc/vehicle/news.scope").unlink()          # as the image's build leaves it
        self.token("news", RIGHTS.removeprefix("group:ivx-news "))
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
                            "--bind", f"{a}/libexec", "/usr/libexec", "--bind", f"{a}/share-ivx", "/usr/share/ivx", "--bind", f"{a}/sound", "/usr/share/wireplumber", "--bind", f"{a}/theia", "/usr/lib/theia",
                            "--bind", f"{a}/system", "/usr/lib/systemd/system", "--bind", f"{a}/tmpfiles.d", "/usr/lib/tmpfiles.d", "--bind", f"{a}/rules.d", "/usr/lib/udev/rules.d", "--bind", f"{a}/var", "/var", "--bind", f"{a}/etc", "/etc/ivx", "--bind", f"{a}/opt", "/opt", "--bind", f"{a}/modules", "/usr/share/mender/modules/v3", "--ro-bind", f"{a}/kuksa", "/etc/kuksa-val", "--bind", f"{a}/group", "/etc/group", "--bind", f"{a}/passwd", "/etc/passwd", "--ro-bind", str(self.shop.out), "/shop",
                            "--ro-bind", f"{a}/bin", "/car", "--ro-bind", ARTIFACT, "/tool/mender-artifact", "--ro-bind", f"{a}/trust", "/security-zone/trust/release", "--ro-bind", str(FILES), "/files", "--clearenv", "--setenv", "IVX_BUNDLE_PROC", "/var/proc", "--setenv", "PATH", "/car:/tool:/usr/bin:/usr/sbin", "--setenv", "HOME", "/var/root",
                            "--setenv", "IVX_BUNDLE_WAIT_S", str(getattr(self, "wait", 5)), "--setenv", "IVX_BUNDLE_STABLE_S", str(getattr(self, "stable", 0)), "--setenv", "IVX_BUNDLE_PARKED_S", "30", "--setenv", "IVX_BUNDLE_TELL_S", "10", "sh", "-c", command],
                           capture_output=True, text=True, timeout=60)
        self.said += f"$ {command}\n{r.stdout}{''.join(x + chr(10) for x in r.stderr.splitlines() if 'Alien' not in x and 'you know what' not in x)}-> {r.returncode}\n"
        return r

    def module(self, state):
        return self.sh(f"{getattr(self, 'by', 'ivx-bundle')} {state} /var/work").returncode

    def mender(self, bundle, cut=None, commit=True):
        """What Mender does with a deployment. cut: the name of the place where the power goes. True: installed and committed."""
        self.sh(f"rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/{bundle} /var/work/files")
        return self.go_on(cut, commit)

    def one(self, what, cut=None):
        """ivx-bundle's own words, as ivx-plugind calls them: (0 or 1, stdout, the last line on stderr)"""
        if cut:
            self.sh(f"touch /var/play/cut-{cut}")
        r = self.sh("ivx-bundle " + " ".join(f"/shop/single/{w[1:]}.mender" if w[0] == "@" else w for w in what.split()))
        assert not cut or not (self.at / f"var/play/cut-{cut}").exists(), "the power did not go: that place was not passed"
        return r.returncode, r.stdout, (r.stderr.splitlines() or [""])[-1].removeprefix("ivx-bundle: ")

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
        programs = {n for n in out if not n.startswith(("ivx-config-", "ivx-plugin-persona-"))}       # a configuration has no program, nor has a person
        for name in programs:
            short = name.removeprefix("ivx-plugin-")
            f = self.at / "libexec/ivx" / name
            assert (f if f.exists() else f.parent / short / short).read_text().split()[0] == out[name], f"{name}: rpm says {out[name]}, the disk not"
        assert {"ivx-plugin-" + f.name if f.is_dir() else f.name for f in (self.at / "libexec/ivx").iterdir()} - {"ivx-target-apply", "ivx-plugins"} == programs, "a file that no package has"
        self.of_image = {k: out.get(k) for k in OF_IMAGE}
        return {k.removeprefix("ivx-plugin-"): v for k, v in out.items() if k not in (*OF_IMAGE, "qtbase")}

    @property
    def image(self):
        """What rpm and the disk say of the image's packages, now"""
        self.has()
        return self.of_image

    def state(self):
        d = self.at / "var/lib/ivx/bundles"
        return ((d / "state").read_text().split()[1::2] if (d / "state").exists() else None, (d / "mark").exists(), sorted(x.name for x in d.iterdir() if x.is_dir() and x.name != ".signed"))

    def token(self, name, scopes, iat=1):
        """A token as the image's build makes it, but for its signature."""
        claims = base64.urlsafe_b64encode(json.dumps({"sub": name, "iat": iat, "scope": scopes, "?": "~~~"}, separators=(",", ":")).encode()).rstrip(b"=")
        (self.at / f"etc/vehicle/{name}.token").write_bytes(b"x." + claims + b".x")

    def rights(self, public="public"):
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
            assert subprocess.run(["openssl", "dgst", "-sha256", "-verify", self.shop.out / public, "-signature", self.at / "var/s"], input=body, capture_output=True).returncode == 0
            assert head == {"alg": "RS256", "typ": "JWT"} and claims["sub"] == f.stem and claims["aud"] == ["kuksa.val"] and claims["exp"] - claims["iat"] == 15 * 31556952
            assert f.stat().st_mode & 0o777 == (0o600 if f.stem in ("core", "day") or "Newspaper" in claims["scope"] else 0o640), oct(f.stat().st_mode)    # these name no group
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
        shutil.copy(car.at / "passwd", base)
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


def call_waited_for(car):
    """parked, but a call is on: it waits, and lays when the call is over"""
    at = heard(car)
    (car.at / "var/play/calls").write_text("2\n")
    assert car.mender("2") and car.has() == all_of("2"), car.said
    said, waits = at.read_text().splitlines(), "installing|waiting for the call to end|"
    assert said[:4] == ["installing|", waits, "installing|", "done|||"], said
    assert (car.at / "var/play/calls").read_text() == "0\n", "it did not ask again"


def call_not_over(car):
    """a call that does not end within parked's limit: nothing is touched, and the reason is the call"""
    (car.at / "var/play/calls").write_text("100\n")
    assert not car.mender("2") and "not now: a call did not end" in car.said, car.said
    untouched(car)


def call_and_driving(car):
    """one wait for both: first for the car to be parked, then for the call to end, each said when it begins"""
    at = heard(car)
    (car.at / "var/play/calls").write_text("1\n")
    (car.at / "var/play/car").write_text("later\n")
    (car.at / "var/play/asked").write_text("x\n")           # parked after 5 s: the call begins between two tellings of the interval
    assert car.mender("2") and car.has() == all_of("2"), car.said
    said = at.read_text().splitlines()
    assert said[:5] == ["installing|", "installing|waiting for the car to be parked|", "installing|waiting for the call to end|", "installing|", "done|||"], said


def call_market(car):
    """on the marketplace's road a call refuses at once: nothing changed, no lock kept, the call not waited for"""
    (car.at / "var/play/calls").write_text("100\n")
    for what in ("plugin @chess1.1.0", "remove radio"):
        clock = (car.at / "var/play/clock").read_text()
        assert car.one(what)[::2] == (1, "not while a call is on"), car.said
        assert (car.at / "var/play/clock").read_text() == clock, "it waited"
    assert car.sh("flock -n /var/lib/ivx/bundles/.lock true").returncode == 0, "the lock is kept"
    assert not (car.at / "var/lib/ivx/bundles/.new").exists() and not (car.at / "var/lib/ivx/bundles/.work").exists()
    untouched(car)
    (car.at / "var/play/calls").write_text("0\n")
    assert car.one("plugin @chess1.1.0")[0] == 0, "after the call it goes in"


def call_no_ofono(car):
    """no oFono, a bus that hangs, an answer that cannot be read: no call is counted, that is said once, and the change goes in"""
    for how, says in (("no-ofono", "the phones' service does not answer"), ("bus-hangs", "the phones' service does not answer"),
                      ("bus-garbles", "the phones' service does not answer"), ("calls-garble", "a phone's calls cannot be read")):
        (car.at / f"var/play/{how}").write_text("")
        for what in ("plugin @chess1.1.0", "remove chess"):
            car.said = ""
            assert car.one(what)[0] == 0, (how, car.said)
            assert car.said.count(says + ": no call is counted") == 1, (how, car.said)
        (car.at / f"var/play/{how}").unlink()
    (car.at / "var/play/no-ofono").write_text("")
    assert car.mender("2") and car.has() == all_of("2"), car.said


def call_not_on_the_way_back(car):
    """neither an undo nor the start after a cut asks whether a call is on: what goes back goes back at once"""
    assert car.mender("2", commit=False)
    (car.at / "var/play/calls").write_text("100\n")
    bus = car.at / "var/play/bus"
    bus.unlink(missing_ok=True)
    assert car.module("ArtifactRollback") == 0 and car.has() == all_of("1") and not bus.exists(), car.said
    (car.at / "var/play/calls").write_text("0\n")
    assert car.mender("2", cut="start") is None and car.state()[1]
    (car.at / "var/play/calls").write_text("100\n")
    bus.unlink(missing_ok=True)
    code, then = car.starts()
    assert code == 0 and then == all_of("1") and car.has() == all_of("1") and not bus.exists(), (code, then, car.said)


def call_cut(car):
    """the power goes while it waits for a call to end: nothing was begun, so the next start has nothing to finish"""
    (car.at / "var/play/calls").write_text("100\n")
    assert car.mender("2", cut="call") is None
    assert not car.state()[1], "a mark was left"
    code, then = car.starts()
    assert code == 0 and then == all_of("1"), (code, then)
    untouched(car)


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


def sound(car):
    """the sound server starts anew when a bundle changed its settings or took them away, also on the way back, and not for a plugin that comes or goes"""
    begun = car.at / "var/play/begun"

    def anew():
        said = begun.read_text() if begun.exists() else ""
        begun.unlink(missing_ok=True)
        return said.count("try-restart pipewire.service")

    assert car.mender("more") and anew() == 1
    assert car.one("remove news")[0] == 0 and "news" not in car.has() and anew() == 0, "a plugin went"
    assert car.module("ArtifactRollback") == 0 and "news" in car.has() and anew() == 0, "a plugin came"
    assert car.mender("2") and anew() == 1, "the settings are gone"
    assert car.mender("more") and anew() == 1 and car.module("ArtifactRollback") == 0 and anew() == 1, "back to others"
    assert car.mender("more") and anew() == 1 and not car.mender("lessbad") and "does not run:" in car.said and anew() == 2, "to others and, as they do not run, back at once"


def env_file(car):
    """a group of Theia's whose environment file a bundle changed, also on the way back, is started anew though its own file is the same; no other"""
    for name, read in (("other", "-/usr/libexec/ivx/ivx-system-ui"), ("still", "-/usr/share/ivx/nothing.env")):
        (car.at / f"theia/tree.d/{name}.json").write_text('{"name": "%s", "children": [{"env_files": ["%s"]}]}\n' % (name, read))
    tree = car.at / "var/play/tree"

    def anew():
        said = tree.read_text() if tree.exists() else ""
        tree.unlink(missing_ok=True)
        return [said.count(f"reload --check {g}") for g in ("other", "still")]

    assert car.mender("more") and anew() == [1, 0]
    assert car.module("ArtifactRollback") == 0 and anew() == [1, 0], "back to the former file"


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


def token_staging(car):
    """a stale staging file must never be reused for a different group"""
    target = car.at / "var/play/untouched"
    target.write_text("unchanged")
    (car.at / "etc/vehicle/.new").symlink_to("/var/play/untouched")
    assert car.mender("2") and car.rights() == MADE, car.said
    assert target.read_text() == "unchanged"


def vehicle_key_comes(car):
    """a bundle brings the unit's own key for the first time: it is made before the tokens are signed, and they are the unit's"""
    assert car.mender("vkey"), car.said
    assert car.rights("unit-public") == MADE, car.said
    assert (car.at / "var/play/vkey").read_text().split() == ["made"], car.said
    assert car.mender("vkeywider") and "News.B" in car.rights("unit-public")["news"], car.said
    assert (car.at / "var/play/vkey").read_text().split() == ["made"], "the key was made anew"


def vehicle_key_back(car):
    """the way back from it takes the package out: the former key signs again"""
    assert car.mender("vkey") and car.module("ArtifactRollback") == 0, car.said
    assert car.has() == all_of("1") and car.rights() == MADE and not (car.at / "etc/vehicle-key").exists(), car.said


def vehicle_key_stray(car):
    """a key folder without the package signs nothing"""
    (car.at / "etc/vehicle-key").mkdir()
    shutil.copy(car.shop.out / "unit-key", car.at / "etc/vehicle-key/jwt.key")
    assert car.mender("2") and car.rights() == MADE, car.said


def vehicle_key_interrupted(car):
    """an interrupted first start left the key but never finished the service"""
    (car.at / "etc/vehicle-key").mkdir()
    shutil.copy(car.shop.out / "unit-key", car.at / "etc/vehicle-key/jwt.key")
    vehicle_key_fails(car)


def vehicle_key_absent(car):
    """a successful service call alone is insufficient if the key is missing"""
    (car.at / "var/play/key-absent").write_text("")
    assert not car.mender("vkey"), car.said
    assert car.has() == all_of("1") and car.rights() == MADE and car.state() == ONE, car.said


def vehicle_key_diagnostic(car):
    """a failed signer gives a short error and no private diagnostics"""
    tool = car.at / "bin/openssl"
    tool.write_text("""#!/bin/sh
if [ "$3" = -sign ] && [ "$4" = /etc/ivx/vehicle-key/jwt.key ]; then
    echo private-diagnostic >&2
    exit 1
fi
exec /usr/bin/openssl "$@"
""")
    tool.chmod(0o755)
    assert not car.mender("vkey"), car.said
    assert "private-diagnostic" not in car.said and "no token for news" in car.said
    assert car.state() == ONE and car.rights() == MADE


def vehicle_key_encoding(car):
    """an interrupted encoder must not publish a partial token"""
    tool = car.at / "bin/openssl"
    tool.write_text("""#!/bin/sh
if [ "$1" = base64 ] && [ -f /etc/ivx/vehicle-key/jwt.key ] && [ ! -e /var/play/failed-encoder ]; then
    touch /var/play/failed-encoder
    exit 1
fi
exec /usr/bin/openssl "$@"
""")
    tool.chmod(0o755)
    assert not car.mender("vkey"), car.said
    assert (car.at / "var/play/failed-encoder").exists()
    assert car.state() == ONE and car.rights() == MADE


def vehicle_key_fails(car):
    """the key cannot be made: nothing is signed with another, and the car goes back"""
    (car.at / "var/play/key-fails").write_text("")
    assert not car.mender("vkey") and "was not made" in car.said, car.said
    assert car.has() == all_of("1") and car.rights() == MADE and car.state() == ONE, car.said


def not_its_own(car):
    """what another sets, what nobody sets, what is another's alone to read, by a wide word too; to provide; words that are none: refused"""
    for how in WRONG:
        car.said = ""
        assert not car.mender(how) and "refused: rights" in car.said and "news: " in car.said, (how, car.said)
        untouched(car)


def provided(car):
    """what a program senses for the car it may give when a row of the ledger names that path and its package; no other path, no wide word, no other package"""
    for how in ("daywide", "dayelse", "dayabove", "dayother"):
        car.said = ""
        assert not car.mender(how) and "refused: rights" in car.said and "day: provide" in car.said, (how, car.said)
        untouched(car)
    assert car.mender("day") and car.rights() == MADE | {"day": "provide:Vehicle.Cabin.Day"}, car.said


def helper(car):
    """her helper that says day or night comes for the first time, in one bundle, and brings its token's group itself; no other package, list or plugin has that group"""
    grouped = car.at / "var/play/grouped"
    wrong = (("dnfile", "nina-more: the group nina-daynight is not its own"), ("dnother", "nina-daynight: the group nina-daynight is not its own"),
             ("dngroup", "news: the group nina-daynight is not its own"))
    for how, word in wrong:
        car.said = ""
        assert not car.mender(how) and word in car.said, (how, car.said)
        untouched(car)
    assert car.one("plugin @dngroup")[0] == 1
    untouched(car)
    assert car.mender("dn") and car.rights() == MADE | {"nina-daynight": "provide:Vehicle.Cabin.DayNight"}, car.said
    assert "nina-daynight" in grouped.read_text().split()
    assert car.mender("dnless") and car.rights() == MADE, car.said          # without the package there is no token of that name
    for how, word in wrong:                 # now the car has that group: it is still nobody else's
        car.said = ""
        assert not car.mender(how) and word in car.said and car.rights() == MADE, (how, car.said)


def helper_token(car):
    """a token that is not its group's alone, or whose group was not made, is no token: the car goes back, and says so"""
    assert not car.mender("dnunmade") and "invalid group" in car.said and car.has() == all_of("1") and car.state() == ONE and "nina-daynight" not in car.rights(), car.said
    for how in ("token-group", "token-mode"):
        (car.at / "var/play" / how).write_text("")
        car.said = ""
        assert not car.mender("dn", commit=False), how
        assert "is not its group's alone" in car.said and "nina-daynight" not in car.rights(), (how, car.said)
        (car.at / "var/play" / how).unlink()


def set_package(car):
    """what a plugin may set, in a package of its own that asks for the plugin: it is the plugin's, and goes with it"""
    assert not car.mender("strayset") and "radio-set: actuate" in car.said
    assert car.mender("set") and car.rights() == MADE | {"radio-set": "actuate:Vehicle.Cabin.Radio.A"}, car.said
    assert car.mender("less") and car.rights() == MADE, car.said


def signed(car):
    d = car.at / "var/lib/ivx/bundles/.signed"
    return sorted(x.name for x in d.iterdir()) if d.exists() else []


def person_kept(car):
    """a new bundle keeps what a person put in, a newer one than its own, and what they took out; the next bundle too, and Mender's way back has it as it was"""
    assert car.one("plugin @chess1.1.0")[0] == 0 and car.one("plugin @radio")[0] == 0 and car.one("remove news")[0] == 0
    own = "added chess 1.1.0\nchanged radio 1.1.0\nremoved news 0\n"
    has = {"ivx-system-ui": "1", "nina-car-core": "1", "radio": "1.1.0", "chess": "1.1.0"}
    kept = ["ivx-plugin-chess-1.1.0.mender", "ivx-plugin-radio-1.1.0.mender"]
    assert car.one("mine")[1] == own and car.has() == has and signed(car) == kept, (car.one("mine"), signed(car))
    assert car.mender("libs") and car.has() == has | {"lib1": "1", "lib2": "2"} and car.one("mine")[1] == own and car.rights() == {}, car.said
    assert car.state()[0] == ["blibs+1", "b1+3"] and signed(car) == kept and car.one("mine")[1] == own, car.state()
    assert not (car.at / "share-ivx/plugins/news").exists()
    assert car.mender("libs") and car.state()[0] == ["blibs+2", "blibs+1"] and car.has().get("chess") == "1.1.0", car.state()      # the same again: as good as another
    assert car.module("ArtifactRollback") == 0 and car.state()[0] == ["blibs+1", "-"] and car.has().get("chess") == "1.1.0" and "news" not in car.has(), car.state()
    assert car.one("plugin @news")[0] == 0 and car.one("remove chess")[0] == 0 and car.one("mine")[1] == "changed radio 1.1.0\nchanged news 1.1.0\n", car.one("mine")


def person_partial(car):
    """a partial one goes to a car whose person changed plugins of the bundle that it starts from: what they changed stays, and the next partial one goes in too; also over a plugin that it brings itself"""
    at = car.at / "var/lib/ivx/bundles"
    assert car.one("plugin @radio")[0] == 0 and car.one("plugin @chess1.1.0")[0] == 0 and car.state()[0][0] == "b1+2"
    assert car.mender("part"), car.said
    has = all_of("1") | {"radio": "1.1.0", "chess": "1.1.0", "news": "1.1"}
    assert car.has() == has and car.one("mine")[1] == "changed radio 1.1.0\nadded chess 1.1.0\n" and car.state()[0] == ["bpart+1", "b1+2"], (car.said, car.has(), car.state())
    assert car.mender("part2") and car.has() == has | {"news": "1.2"} and car.state()[0] == ["bpart2+1", "bpart+1"], (car.said, car.state())
    assert len(list((at / ".base").iterdir())) == 2, "of the bundle now and the former"
    assert car.module("ArtifactRollback") == 0 and car.has() == has and car.state()[0] == ["bpart+1", "-"]
    assert car.one("remove radio")[0] == 0 and car.one("remove chess")[0] == 0 and car.mender("less") and car.mender("2") and car.one("mine")[1] == "removed radio 1.1.0\n", (car.one("mine"), car.state())


def person_partial_lays(car):
    """a partial one lays only what changed on a car with a person's own plugins too, forth, back and for the next one; a whole one lays all"""
    assert car.one("plugin @radio")[0] == 0 and car.one("plugin @chess1.1.0")[0] == 0 and car.state()[0][0] == "b1+2"
    before = laid(car)
    assert car.mender("part") and car.state()[0] == ["bpart+1", "b1+2"] and changed(car, before) == {"news"}, (car.said, changed(car, before))
    assert "1 of its 5 packages" in car.said, car.said
    assert car.module("ArtifactRollback") == 0 and car.has() == all_of("1") | {"radio": "1.1.0", "chess": "1.1.0"} and changed(car, before) == {"news"}, changed(car, before)
    car.module("Cleanup")
    assert car.mender("part") and car.one("remove chess")[0] == 0 and car.state()[0][0] == "bpart+2", (car.said, car.state())
    before = laid(car)
    assert car.mender("part2") and car.has()["news"] == "1.2" and changed(car, before) == {"news"}, (car.said, changed(car, before))
    before = laid(car)
    assert car.mender("2") and changed(car, before) >= {"ivx-system-ui", "nina-car-core"}, (car.said, changed(car, before))


def person_gone(car):
    """a bundle that lets a package go, by its name, goes in too when a person has a plugin of their own; one that forgets it does not"""
    assert car.mender("libs") and car.one("plugin @chess1.1.0")[0] == 0 and car.state()[0][0] == "blibs+1"
    has = all_of("1") | {"lib1": "1", "lib2": "2", "chess": "1.1.0"}
    assert not car.mender("1") and "no new version of lib1 lib2" in car.said and car.has() == has, car.said
    assert car.mender("nolib") and car.has() == {k: v for k, v in has.items() if k != "lib1"} and car.one("mine")[1] == "added chess 1.1.0\n", car.said
    assert car.module("ArtifactRollback") == 0 and car.has() == has, (car.said, car.has())
    assert car.mender("nolib") and car.one("remove chess")[0] == 0 and "lib1" not in car.has(), car.said


def person_lets_go(car):
    """a plugin that a bundle lets go by its name goes, though a person has a newer one or put it in themselves; what they did else stays"""
    assert car.one("plugin @radio")[0] == 0 and car.one("plugin @chess1.1.0")[0] == 0
    assert car.mender("partless") and "radio" not in car.has() and "radio goes: this software lets it go" in car.said, car.said
    assert car.has().get("chess") == "1.1.0" and car.one("mine")[1] == "added chess 1.1.0\n", car.one("mine")
    assert car.mender("chessless") and car.has() == all_of("2") and "chess goes: this software lets it go" in car.said and car.one("mine")[1] == "", (car.said, car.has())


def person_partial_elsewhere(car):
    """a person's change does not open the car to a partial one of another bundle"""
    assert car.one("plugin @chess1.1.0")[0] == 0
    was = car.state()
    assert not car.mender("part2") and "it starts from bpart, this car has b1+1" in car.said and car.state()[0] == was[0], car.said


def person_partial_out(car):
    """what a person took out stays out over a partial one that has it as before, and over one that brings a new one; a car whose own of the bundle is lost is refused"""
    assert car.one("remove radio")[0] == 0 and car.one("remove news")[0] == 0 and car.mender("part"), car.said
    assert car.has() == {"ivx-system-ui": "1", "nina-car-core": "1"} and car.one("mine")[1] == "removed radio 0\nremoved news 0\n", (car.has(), car.one("mine"))
    shutil.rmtree(car.at / "var/lib/ivx/bundles/.base")
    was = car.state()
    assert not car.mender("part2") and "it has no ivx-plugin-radio" in car.said and car.state()[0] == was[0], car.said


def person_newer(car):
    """the newer one of the person's and the bundle's: with the bundle's the plugin is the bundle's again, and goes with it; the person's stays when a bundle comes without it, if the car has its signed file"""
    assert car.one("plugin @chess1.1.0")[0] == 0
    assert car.mender("chess1.2.0") and car.has().get("chess") == "1.2.0" and car.one("mine")[1] == "" and car.state()[0][0] == "bchess1.2.0", (car.one("mine"), car.state())
    assert car.mender("libs") and "chess" not in car.has(), "the bundle's own went with it"
    assert car.one("plugin @chess1.2.0")[0] == 0 and car.mender("chess1.1.0") and car.has().get("chess") == "1.2.0" and car.one("mine")[1] == "changed chess 1.2.0\n", car.one("mine")
    assert car.mender("libs") and car.has().get("chess") == "1.2.0" and car.one("mine")[1] == "added chess 1.2.0\n", (car.said, car.one("mine"))
    assert car.mender("chess1.1.0") and car.has().get("chess") == "1.2.0" and car.one("mine")[1] == "changed chess 1.2.0\n", "and a bundle that has it again, older"
    (car.at / "var/lib/ivx/bundles/.signed/ivx-plugin-chess-1.2.0.mender").unlink()
    assert car.mender("libs") and "chess" not in car.has() and car.one("mine")[1] == "" and "chess 1.2.0 is not kept: this car has no signed file of it" in car.said, car.said


def older_refused(car):
    """an older version of a plugin than the car ever ran is refused, also when it was taken out, or came by a bundle; the same one is not, and what never ran does not count"""
    at = car.at / "var/lib/ivx/bundles/highest"
    old = "chess 1.1.0 is older than 1.2.0, which this car had"
    assert car.one("plugin @chess1.1.0")[0] == 0 and "chess 1.1.0\n" in at.read_text() == car.one("highest")[1], car.said
    assert car.one("plugin @chessbad")[0] == 1 and "chess 1.1.0\n" in at.read_text(), "1.3.0 did not run: it was never had"
    assert car.one("plugin @chess1.2.0")[0] == 0 and "chess 1.2.0\n" in at.read_text()
    was = car.state(), car.has()
    assert car.one("plugin @chess1.1.0")[2].endswith(old) and (car.state(), car.has()) == was, car.said
    assert car.one("remove chess")[0] == 0 and car.one("plugin @chess1.1.0")[2].endswith(old) and "chess" not in car.has(), car.said
    assert car.one("plugin @chess1.2.0")[0] == 0 and car.one("plugin @chess1.2.0")[0] == 0, "the same one again: " + car.said
    assert car.one("plugin @chess1.10.0")[0] == 0 and "chess 1.10.0\n" in at.read_text(), "10 is more than 2: " + car.said
    assert car.one("plugin @chess1.2.0")[0] == 1 and len([x for x in at.read_text().splitlines() if x.startswith("chess ")]) == 1, at.read_text()


def older_by_bundle(car):
    """what a bundle brought counts too, once it is committed; a bundle itself may bring an older one; and a car from before this was written down knows what it has"""
    at = car.at / "var/lib/ivx/bundles/highest"
    assert car.mender("chess1.2.0", commit=False) and not at.exists() and car.module("ArtifactRollback") == 0, car.said
    car.module("Cleanup")
    assert car.one("plugin @chess1.1.0")[0] == 0, "it was taken back before it was good: " + car.said
    assert car.mender("chess1.2.0") and "chess 1.2.0\n" in at.read_text(), car.said
    at.unlink()
    assert car.one("plugin @chess1.1.0")[2].endswith("chess 1.1.0 is older than 1.2.0, which this car had") and "chess 1.2.0\n" in at.read_text(), car.said
    assert car.mender("chess1.1.0") and car.has()["chess"] == "1.1.0" and "chess 1.2.0\n" in at.read_text(), "a bundle is one whole: " + car.said
    at.write_text("chess 1.0.0\n$(touch /var/play/x) 9.9.9\nchess ../..\n")                                    # what is there counts, whatever is written
    assert car.one("plugin @chess1.1.0")[0] == 0 and at.read_text() == "chess 1.1.0\n", at.read_text()


def other_make(car):
    """a plugin that was built with another Qt, does not say with which, or is for another machine is refused by what it says itself; with the bundle that brings another Qt a person's is left, and said"""
    was = car.state(), car.has()
    for one, why in (("qtother", "it was built with Qt 6.13.0, and this car has 6.12.0"), ("qtunsaid", "it does not say with which Qt it was built"), ("machine", "the packages do not go together")):
        assert car.one("plugin @" + one)[2] == "refused: " + why and (car.state(), car.has()) == was, car.said


def asked_for(car):
    """with the name and version that were asked for, only that one is taken; half of it is none"""
    was = car.state(), car.has()
    for more in ("chess 1.2.0", "radio 1.1.0", "chess", "chess 1.1.0 x", "* *"):
        code, _, why = car.one("plugin @chess1.1.0 " + more.replace("*", "'*'"))
        assert code == 1 and (car.state(), car.has()) == was and (len(more.split()) != 2 or why == "refused: it is chess 1.1.0, and another was asked for"), (more, car.said)
    assert car.one("plugin @chess1.1.0 chess 1.1.0")[0] == 0 and car.has()["chess"] == "1.1.0", car.said


def person_other_qt(car):
    """a bundle with another Qt: a person's plugin of the former one is left out and said, and the bundle goes in"""
    on(car, "qt12")
    assert car.one("plugin @chess1.1.0")[0] == 0, car.said
    assert car.mender("qt13") and "chess" not in car.has() and "chess 1.1.0 is not kept: it was built with Qt 6.12.0, and this car has 6.13.0" in car.said, car.said


def plugin_rights(car):
    """a plugin that was built with other rights than the car has for it is refused, in words that say what helps, and nothing is changed; after the bundle with those rights it is taken"""
    why = "this version needs a system update first"
    code, _, said = car.one("plugin @rights-same")               # a car that has none for it
    assert code == 1 and why in said, said
    untouched(car)
    on(car, "rights1")
    before = car.has(), laid(car), car.state()
    for other in ("more", "others"):
        code, _, said = car.one("plugin @rights-" + other)
        assert code == 1 and why in said and (car.has(), laid(car), car.state()) == before, (other, said)
    assert car.one("plugin @rights-same")[0] == 0 and car.has() == before[0] | {"chess": "1.1.0"}, car.said
    assert car.one("plugin @rights-more")[0] == 1 and why in car.said and car.has()["chess"] == "1.1.0", car.said
    # The bundle has other rights than the person's plugin was built with: it is left out and said, and the bundle goes in
    assert car.mender("rights2") and "chess" not in car.has() and "chess 1.1.0 is not kept: " + why in car.said, car.said
    assert car.one("plugin @rights-more")[0] == 0 and car.has()["chess"] == "1.2.0", car.said


def plugin_rights_kept(car):
    """a person's plugin goes along with a bundle that has the rights it was built with"""
    on(car, "rights1")
    assert car.one("plugin @rights-same")[0] == 0, car.said
    assert car.mender("rightskept") and car.has()["chess"] == "1.1.0", car.said


def heard(car):
    """Where all that the module tells of an update is written from now on."""
    step = car.at / "libexec/ivx-update/step"
    step.parent.mkdir(exist_ok=True)
    step.write_text('#!/bin/sh\nprintf "%s|" "$@" >> /var/play/steps; echo >> /var/play/steps\n')
    step.chmod(0o755)
    return car.at / "var/play/steps"


def person_not_kept(car):
    """what does not go with the new bundle, or is not signed by a key of today, is left and said, and the bundle is taken; what belongs to the car comes back"""
    assert car.one("plugin @chess1.1.0")[0] == 0 and car.one("plugin @radio")[0] == 0 and car.one("remove news")[0] == 0
    assert car.mender("newsown") and car.has().get("news") == "3" and "news comes back: it belongs to the car" in car.said and car.one("mine")[1] == "added chess 1.1.0\nchanged radio 1.1.0\n", car.said
    at = heard(car)
    shutil.copy(car.shop.out / "single/stranger.mender", car.at / "var/lib/ivx/bundles/.signed/ivx-plugin-chess-1.1.0.mender")         # the key has changed since
    assert car.mender("libs") and "chess" not in car.has() and "chess 1.1.0 is not kept: it is not signed by this fleet's release key" in car.said and "chess 1.1.0 is not kept: it is not signed" in car.one("record")[1] and car.has().get("radio") == "1.1.0", car.said
    assert not list((car.at / "var/lib/ivx/bundles/blibs+1").glob("ivx-plugin-chess*"))
    assert car.mender("libs2") and car.has() == all_of("2") | {"lib1": "1", "lib2": "2"} and "radio 1.1.0: not as the person had it: the packages do not go together" in car.said, car.said      # it wants the other shell
    assert car.one("mine")[1] == "" and car.state()[0][0] == "blibs2"
    assert "failed" not in at.read_text(), "told as failed, and the bundle went in: " + at.read_text()


def plus(car):
    """a bundle called NAME+NUMBER is refused: so only a car calls its own, and the way back knows them by it"""
    assert not car.mender("libs+3") and "NAME+NUMBER is what only a car calls its bundle" in car.said, car.said
    untouched(car)


def person_clash(car):
    """the person's file is called as one of the new bundle's: it is left, and the bundle is whole"""
    assert car.one("plugin @clash")[0] == 0 and car.has().get("chess") == "1.1.0", car.said
    assert car.mender("libs") and car.has() == all_of("1") | {"lib1": "1", "lib2": "2"} and "chess 1.1.0: not as the person had it" in car.said, car.said


def person_does_not_run(car):
    """a person's plugin that does not run with the new bundle: back as it was, and the reason and the record say which one; without it the update goes in"""
    assert car.one("plugin @lone")[0] == 0 and car.one("plugin @radio")[0] == 0 and car.one("record")[1] == "", car.said
    before, state = car.has(), car.state()[0]
    assert not car.mender("libs") and car.has() == before and car.state()[0][0] == state[0], (car.has(), car.state())
    assert "blibs+1 is not good: chess 1.1.0, which a person put in, does not run with it" in car.said, car.said
    said = car.one("record")[1].splitlines()
    assert len(said) == 1 and said[0].split(" ", 1)[1] == "blibs+1 goes back: chess 1.1.0, which a person put in, does not run with it. With that taken out the update goes in", said
    assert car.one("remove chess")[0] == 0 and car.mender("libs") and car.has().get("radio") == "1.1.0" and "chess" not in car.has(), car.said


def person_cut(car):
    """the power goes while a bundle with the person's part is laid: the car has its former one, with all of it"""
    assert car.one("plugin @chess1.1.0")[0] == 0 and car.one("remove news")[0] == 0
    before, state = car.has(), car.state()[0]
    assert car.mender("libs", cut="start") is None and car.state()[1], car.state()
    assert car.starts()[0] == 0 and car.has() == before and car.state()[0][0] == state[0] and not car.state()[1], (car.has(), car.state())
    assert car.mender("libs") and car.has() == before | {"lib1": "1", "lib2": "2"}, car.said


def system_part(car):
    """what only a bundle brings for a plugin: it stays when a person exchanges the plugin or takes it out, its rights are there while the plugin is, and it goes with a bundle"""
    assert not car.mender("othersystem") and "radio-set: actuate" in car.said                 # of another plugin's name
    its = {"radio": "actuate:Vehicle.Cabin.Radio.B", "radio-set": "actuate:Vehicle.Cabin.Radio.A"}
    there = lambda: {n for n in ("ivx-radio-system", "ivx-radio-system-set") if car.sh(f"rpm -q {n} >/dev/null && echo yes || true").stdout.strip() == "yes"}  # noqa: E731
    assert car.mender("system") and car.rights() == MADE | its and len(there()) == 2, car.said
    starts = lambda: int((car.at / "var/play/ivx-radio-system.service").read_text())  # noqa: E731
    before = starts()
    assert car.one("plugin @radio")[0] == 0 and car.has()["radio"] == "1.1.0" and car.rights() == MADE | its and len(there()) == 2, car.said
    assert starts() > before, "its unit runs the plugin's old program on"        # the programs of such a unit may be the plugin's
    assert car.one("remove radio")[0] == 0 and "radio" not in car.has() and car.rights() == MADE and len(there()) == 2, (car.rights(), car.said)
    assert "ivx-radio-system.service" in (car.at / "var/play/stopped").read_text().split(), "its unit runs on without the plugin"
    assert car.one("plugin @radio")[0] == 0 and car.rights() == MADE | its, (car.rights(), car.said)
    assert car.one("remove radio")[0] == 0 and car.mender("system") and "radio" not in car.has() and car.rights() == MADE and len(there()) == 2, (car.rights(), car.said)    # a bundle lays its lists of rights anew
    assert car.mender("2") and not there() and car.rights() == MADE, car.said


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
    car.token("news", RIGHTS.removeprefix("group:ivx-news "), 2500000000)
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


def waits_for_a_path(car):
    """a program that waits for a device that is not plugged in is no broken one; with the device there, or beside one that waits for none, it is"""
    for v in ("2.1", "2.4"):
        car.said = ""
        assert car.mender("waits" + v), (v, car.said)
        assert "ivx-plugin-radio waits for what it needs" in car.said and car.has()["radio"] == v, (v, car.has(), car.said)
    assert car.mender("1"), car.said
    for v in ("2.2", "2.3"):
        car.said = ""
        assert not car.mender("waits" + v) and "ivx-plugin-radio" in car.said.split("does not run:")[1].split("\n")[0], (v, car.said)
        assert "waits for what it needs" not in car.said and car.has() == all_of("1"), (v, car.has(), car.said)


def slow(car):
    """a slow car: the groups alone take longer than all the time there is for the units, and the shell is up a while after: it is good"""
    assert car.mender("7") and car.has() == all_of("7") and "it took:" in car.said


def when_asked(car):
    """a unit that nothing starts with the car (D-Bus does, when it is asked for) does not run: no reason against the bundle; it is not started, and anew only if it runs"""
    assert car.mender("asked") and car.has() == all_of("2") | {"ivx-asked": "1"}, (car.said, car.has())
    assert not (car.at / "var/play/ivx-asked.service").exists(), "restarted with the others"
    assert "try-restart ivx-asked.service" in (car.at / "var/play/begun").read_text().splitlines()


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
    groups = [line for line in lines if line.startswith("check ")]
    assert len(groups) > 1 and lines == [x for g in groups for x in (g, "apart", "list")], f"the next one is asked for at once, or before the supervisor answers again: {lines}"


def gives_up(car):
    """the supervisor ends itself while the groups are started anew and is there again later: a good bundle is looked at once more and stays"""
    car.wait = 10                                           # the supervisor is away for several looks, 1 s apart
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


def log_given(car):
    """where the car keeps a log for each program, a plugin that names none is given one in its own place, each time it is laid; one that names one keeps it"""
    tree, sent = car.at / "theia/tree.d/ivx-quiet.json", order("quiet", child={"logger": None}).replace(',\n      "logger": null', "") + "\n"
    assert '"logger"' not in sent and "null" not in sent
    (car.at / "etc/plugin-logs").write_text(";max=1M;keep=4\n")
    for v in ("1.0.0", "1.1.0"):
        assert car.one(f"plugin @quiet{v}")[0] == 0, car.said
        now, was = json.loads(tree.read_text()), json.loads(sent)
        assert now["children"][0].pop("logger", None) == "file:/var/log/ivx/ivx-quiet/ivx-quiet.log;max=1M;keep=4" and now == was, now
        assert tree.stat().st_mode & 0o777 == 0o644 and not list(tree.parent.glob("*.new"))
    assert (car.at / "var/play/said-folders").read_text().splitlines() == ["/var/log/ivx/ivx-quiet 2750 ivx-quiet theia -"] * 2
    assert car.one("plugin @chess1.1.0")[0] == 0, car.said
    assert (car.at / "theia/tree.d/ivx-chess.json").read_text() == order("chess") + "\n", "it names its own"
    assert '"logger"' in tree.read_text() and car.one("remove quiet")[0] == 0 and not tree.exists(), car.said


def log_none(car):
    """without that word, or with one that is no limit, a plugin that names no log is laid as it was sent, and runs"""
    tree, sent = car.at / "theia/tree.d/ivx-quiet.json", order("quiet", child={"logger": None}).replace(',\n      "logger": null', "") + "\n"
    assert car.one("plugin @quiet1.0.0")[0] == 0 and tree.read_text() == sent, car.said
    for n, word in enumerate(("", ";max=99M;keep=4\n", ";max=1M;keep=9\n", ';max=1M;keep=4", "user": "root\n', ";max=1M;keep=4\n;max=1M;keep=4\n")):
        (car.at / "etc/plugin-logs").write_text(word)
        assert car.one("remove quiet")[0] == 0 and car.one("plugin @quiet1.0.0")[0] == 0 and tree.read_text() == sent, (word, car.said)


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


# ---- one plugin alone

def list_after_gone(car):
    """a bundle's list on top of a partial one: what that one let go is not asked for again, and what it has and the new one lacks still is"""
    def made(name, start, *parts, gone=()):
        d = car.at / "lists" / name
        d.mkdir(parents=True)
        for p in parts:
            shutil.copy(car.shop.rpm[p], d)
        r = subprocess.run([str(LIST), name, "0.3.3", "6.12.0", str(d), *([str(start), *gone] if start else [])], capture_output=True, text=True)
        return d, r.returncode, r.stderr
    first, code, said = made("l1", None, "ui1", "core1", "news1", "lib1")
    assert code == 0, said
    assert made("l2no", first, "ui1", "core1", "news1")[1] == 1
    second, code, said = made("l2", first, "ui1", "core1", "news1", gone=["lib1"])
    assert code == 0 and "gone lib1" in (second / "bundle").read_text(), said
    third, code, said = made("l3", second, "ui2", "core1", "news1")
    assert code == 0 and "gone" not in (third / "bundle").read_text() and len(list(third.glob("*.rpm"))) == 1, said
    _, code, said = made("l3no", second, "ui2", "core1")
    assert code == 1 and "name them" in said and "lib1" not in said, said
    _, code, said = made("l4", third, "ui1", "core1", "news1")
    assert code == 1 and "older than in the start: ivx-system-ui 1-r0, which had 2-r0" in said, said
    back, code, said = made("l4-back", third, "ui1", "core1", "news1")
    assert code == 0 and "from l3 " in (back / "bundle").read_text(), said


def plugin_alone(car):
    """a new plugin, its next version, and out again; what else a person has stays"""
    d = car.at / "var/lib/ivx/plugins/persona"
    d.mkdir()
    assert car.one("mine") == (0, "", "")
    assert car.one("plugin @chess1.1.0")[0] == 0 and car.has() == all_of("1") | {"chess": "1.1.0"} and car.state() == (["b1+1", "b1"], False, ["b1", "b1+1"]), car.said
    assert (car.at / "var/lib/ivx-plugin-state/chess").is_dir() and "--check ivx-chess" in (car.at / "var/play/tree").read_text()
    assert car.one("mine")[1] == "added chess 1.1.0\n"
    assert car.one("plugin @chess1.2.0")[0] == 0 and car.has()["chess"] == "1.2.0" and car.state() == (["b1+2", "b1+1"], False, ["b1+1", "b1+2"]), car.said
    assert car.one("mine")[1] == "added chess 1.2.0\n" and car.station() == "one"
    assert car.one("remove chess")[0] == 0 and car.has() == all_of("1") and car.one("mine")[1] == "", car.said
    assert car.rights() == MADE and d.is_dir() and not (car.at / "share-ivx/plugins/chess").exists()
    base = [x for x in (car.at / "var/lib/ivx/bundles/b1+3/bundle").read_text().splitlines() if x.startswith("base ")]
    assert len(base) == 1 and base[0].startswith("base b1 "), base


def plugin_leaves_the_rest(car):
    """a plugin that comes, is exchanged, does not run or goes: only it is laid and started anew, and the System UI, which reads the plugins as it starts; the audio service only when the plugin's sound is other than before; never Nina, the configuration or another plugin"""
    on(car, "heard")
    tree, now = car.at / "var/play/tree", lambda: {u: int(f.read_text()) if (f := car.at / f"var/play/{u}.service").exists() else 0 for u in ("ivx-system-ui", "ivx-audiod", "nina-car-core", "ivx-target")}
    for what, does, sound in (("plugin @chess1.1.0", 0, 0), ("plugin @chess1.2.0", 0, 0), ("plugin @chessbad", 1, 0), ("remove chess", 0, 0), ("plugin @loud1.0.0", 0, 1),
                              ("plugin @loud1.1.0", 0, 0), ("plugin @loud1.2.0", 0, 1), ("remove loud", 0, 1)):
        was, files = now(), laid(car)
        tree.write_text("")
        assert car.one(what)[0] == does, (what, car.said)
        assert now() == was | {"ivx-system-ui": was["ivx-system-ui"] + 1 + does, "ivx-audiod": was["ivx-audiod"] + sound}, (what, was, now())
        assert {k: v for k, v in laid(car).items() if k not in ("chess", "loud")} == {k: v for k, v in files.items() if k not in ("chess", "loud")}, (what, "another program was laid again")
        assert {x.split()[-1] for x in tree.read_text().splitlines() if "--check" in x} <= {"ivx-chess", "ivx-loud"}, (what, tree.read_text())
    assert car.has() == all_of("1") | {"ivx-audiod": "1", "ivx-config-emu": "1"} and car.one("mine")[1] == "", car.said


def with_door(car):
    """the System UI of this car has the door: (what it was told since, how often it was started)"""
    f = car.at / "libexec/ivx/ivx-plugins"
    f.write_text(LIVE)
    f.chmod(0o755)
    (car.at / "var/play/core").write_text("radio\nnews\n")
    said = car.at / "var/play/live"

    def told():
        out = said.read_text().splitlines() if said.exists() else []
        said.write_text("")
        (car.at / "var/play/tree").write_text("")
        return out
    return told, lambda: int((car.at / "var/play/ivx-system-ui.service").read_text())


def plugin_live(car):
    """IVI Core takes one plugin in, exchanges it and lets it go while the System UI runs on: a new one is told before its process starts, an exchanged one when it runs, one that goes before its files do"""
    told, starts = with_door(car)
    first = starts()
    for what, does, words in (("plugin @chess1.1.0", 0, ["add chess lies before"]), ("plugin @chess1.2.0", 0, ["replace chess lies runs"]), ("plugin @chessbad", 1, ["replace chess lies runs"]),
                              ("remove chess", 0, ["remove chess lies before"]), ("plugin @chessbad", 1, ["add chess lies before", "remove chess lies runs"]),
                              ("plugin @radio", 0, ["replace radio lies runs"])):
        assert car.one(what)[0] == does and told() == words and starts() == first, (what, words, starts(), car.said)
    assert car.has() == all_of("1") | {"radio": "1.1.0"}, car.said


def plugin_live_refused(car):
    """what IVI Core does not take is not kept: the former one is there again, or none, and the System UI runs on; it is started anew only when it does not take the former one either"""
    told, starts = with_door(car)
    first, no = starts(), car.at / "var/play/live-refuses"
    no.write_text("x\n")
    code, _, said = car.one("plugin @chess1.1.0")
    assert code == 1 and "does not run: the car is as it was" in said and car.has() == all_of("1") and told() == ["add chess lies before", "remove chess lies runs"] and starts() == first, car.said
    assert car.one("plugin @chess1.1.0")[0] == 0 and told() == ["add chess lies before"], car.said
    no.write_text("x\n")
    assert car.one("plugin @chess1.2.0")[0] == 1 and car.has()["chess"] == "1.1.0" and told() == ["replace chess lies runs"] * 2 and starts() == first, car.said
    no.write_text("x\nx\n")
    assert car.one("plugin @chess1.2.0")[0] == 1 and car.has()["chess"] == "1.1.0" and told() == ["replace chess lies runs"] * 2 and starts() == first + 1, car.said
    (car.at / "var/play/live-ends").write_text("")
    assert car.one("plugin @chess1.2.0")[0] == 1 and "a-unit-started-again" in car.said and car.has()["chess"] == "1.1.0", car.said


def plugin_live_keeps(car):
    """one that keeps a library in the System UI: that starts anew for its next version and when it goes, and for no other plugin; a screen that then stays dark is not kept"""
    told, starts = with_door(car)
    first, keeps = starts(), car.at / "var/play/live-keeps"
    assert car.one("plugin @chess1.1.0")[0] == 0 and starts() == first
    keeps.write_text("")
    told()
    assert car.one("plugin @chess1.2.0")[0] == 0 and told() == ["replace chess lies runs"] and starts() == first + 1 and "starts anew for it" in car.said, car.said
    assert car.one("remove chess")[0] == 0 and told() == ["remove chess lies before"] and starts() == first + 2 and car.has() == all_of("1"), car.said
    keeps.unlink()
    (car.at / "var/play/core").write_text("radio\nnews\n")
    assert car.one("plugin @radio")[0] == 0 and starts() == first + 2, car.said
    keeps.write_text("")
    (car.at / "var/play/dark").write_text(f"{starts() + 1}\n")
    assert car.one("plugin @news")[0] == 1 and "ivx-system-ui.service (not up" in car.said and car.has()["news"] == "1", car.said


def own_user(car):
    """each plugin has a user of its own, made once and never another's: its folders are that user's, also what it kept from before; it stays when the plugin goes"""
    play, passwd = car.at / "var/play", car.at / "passwd"
    who = lambda: [line.split(":")[0] for line in passwd.read_text().splitlines()]  # noqa: E731
    assert car.one("plugin @chess1.1.0")[0] == 0 and {"ivx-chess", "ivx-news", "ivx-radio"} <= set(who()) and len(who()) == len(set(who())), car.said     # those that are here get theirs too
    assert all(f"ivx-{n}:ivx-{n} /var/lib/ivx-plugin-state/{n}" in (play / "chowned").read_text() for n in ("chess", "radio"))
    assert car.one("plugin @chess1.2.0")[0] == 0 and car.one("remove chess")[0] == 0 and (play / "users").read_text().split().count("ivx-chess") == 1 and "ivx-chess" in who(), car.said
    for name, why in (("zone", "IVX security zone"), ("update", "another's"), ("a" * 28, "too long")):
        assert car.one("plugin @" + name)[0] == 1 and why in car.said and f"ivx-{name}" not in (play / "users").read_text().split() and not (car.at / f"libexec/ivx/{name}").exists(), car.said
        car.said = ""
    (play / "no-useradd").write_text("")
    assert car.one("plugin @loud1.0.0")[0] == 1 and "ivx-loud" not in who() and car.has() == all_of("1"), car.said


def own_users(car):
    """a whole bundle makes them for all of its plugins, before their folders and keys"""
    assert car.mender("2"), car.said
    assert (car.at / "var/play/users").read_text().split().count("ivx-news") == 1 and "ivx-plugin-state/radio" in (car.at / "var/play/chowned").read_text(), car.said


def little_room(car):
    """what the car has the same is not kept twice and not counted: a disk with room for the rest takes the bundle, one without does not"""
    free, parts = car.at / "var/play/free", car.shop.out / "bundles/heard"
    more = sum(f.stat().st_size // 1024 + 6 for f in parts.iterdir() if f.name.startswith(("ivx-audiod", "ivx-config")))
    free.write_text("10241\n")
    assert not car.mender("heard") and "are wanted" in car.said and car.has() == all_of("1"), car.said
    free.write_text(f"{10240 + more}\n")
    car.said = ""
    assert car.mender("heard"), car.said
    b1, new = car.at / "var/lib/ivx/bundles/b1", car.at / "var/lib/ivx/bundles/bheard"
    same = [f for f in new.glob("*.rpm") if (b1 / f.name).exists()]
    assert len(same) == 4 and all(f.stat().st_ino == (b1 / f.name).stat().st_ino for f in same), sorted(new.iterdir())


def little_room_back(car):
    """the former bundle, sent once more after a commit: its files are here, so it needs room to be laid and none to be kept"""
    assert car.mender("2"), car.said
    b1 = car.at / "var/lib/ivx/bundles/b1"
    were = {f.name: f.stat().st_ino for f in b1.glob("*.rpm")}
    free = car.at / "var/play/free"
    free.write_text("10240\n")
    assert not car.mender("1") and "are wanted" in car.said, car.said           # CONTROL: to be laid it still needs some
    free.write_text(f"{10240 + 4}\n")
    car.said = ""
    assert car.mender("1") and car.has() == all_of("1"), car.said
    assert were and {f.name: f.stat().st_ino for f in b1.glob("*.rpm")} == were, sorted(b1.iterdir())


def spoiled_former(car):
    """a file of the former bundle that is not what its list says is not used again: the one that was sent is"""
    assert car.mender("2"), car.said
    b1 = car.at / "var/lib/ivx/bundles/b1"
    f = next(b1.glob("nina-car-core*.rpm"))
    whole = f.read_bytes()
    f.unlink()                                   # its name alone: what runs may have the same file
    f.write_bytes(whole[:-1] + b"!")
    assert car.mender("1") and car.has() == all_of("1") and f.read_bytes() == whole, car.said


def plugin_of_bundle(car):
    """one that the bundle brought: exchanged, taken out with its rights, and back without them, which only a bundle gives"""
    assert car.one("plugin @radio")[0] == 0 and car.has() == all_of("1") | {"radio": "1.1.0"} and car.one("mine")[1] == "changed radio 1.1.0\n", car.said
    assert car.one("remove news")[0] == 0 and "news" not in car.has() and car.rights() == {}, car.rights()
    assert car.one("mine")[1] == "changed radio 1.1.0\nremoved news 0\n", car.said       # the bundle's says no version here
    assert car.one("plugin @news")[0] == 0 and car.rights() == {} and car.one("mine")[1] == "changed radio 1.1.0\nchanged news 1.1.0\n", car.said


def plugin_refused(car):
    """what is not signed, not what it is called, not whole, not a plugin's alone, or not for this car: refused before anything is laid"""
    for f, why in {"stranger": "not signed", "unsigned": "not signed", "spoiled": "not signed", "kind": "another kind", "called": "is called bundle-9", "title": "and has chess 1.1.0",
                   "sum": "the plugin's packages are not whole", "line": "none of a plugin", "two": "none of a plugin", "more": "not those of its list", "liar": "another version of itself", "notits": "ivx-plugin-chess is not of the plugin",
                   "cars": "may not have: the package nina-car-core", "wide": "may not have: /etc/ivx/vehicle/news.scope", "elsewhere": "do not go together", "nofile": "no such file"}.items():
        code, _, said = car.one("plugin @" + f)
        assert code == 1 and why in said, (f, code, said)
        assert f != "called" or "and has" not in said, "a name that is no plugin's is refused before its payload is opened: " + said
        untouched(car)
    assert not (car.at / "var/lib/ivx/bundles/.work").exists()
    for k in ("release", "spare"):
        (car.at / f"trust/{k}.pem").write_text("")
    code, _, said = car.one("plugin @chess1.1.0")
    assert code == 1 and "not signed" in said, "a car without a key takes nothing: " + said
    untouched(car)


def plugin_spare_key(car):
    """the fleet's second key counts as the first does: a plugin that it signed is laid"""
    assert car.one("plugin @sparekey")[0] == 0 and car.has() == all_of("1") | {"chess": "1.1.0"}, car.said


def plugin_own_only(car):
    """what a plugin may not bring (a unit, a script, another's place, an order to Theia for another program): each refused by its name, nothing laid; one with its own things alone is taken"""
    for case, (_, why) in car.shop.wrong.items():
        code, _, said = car.one("plugin @extra-" + case)
        assert code == 1 and "may not have" in said and why in said, (case, why, code, said)
    untouched(car)
    code, _, said = car.one("plugin @extra-netlinkkey")          # taken by this look; rpm refuses it afterwards: this car's System UI does not know the word
    assert code == 1 and "may not have" not in said and "do not go together" in said, said
    assert car.one("plugin @extra-most")[0] == 0 and car.one("remove extra")[0] == 0, car.said
    (car.at / "libexec/ivx/extra/lib").mkdir(parents=True)
    (car.at / "libexec/ivx/extra/lib/of-another").write_text("1.1.0\n")
    car.sh("rpm -U --nodeps --replacefiles /shop/extra/another/rpms/noarch/another-1-r0.noarch.rpm")
    code, _, said = car.one("plugin @extra-taken")
    assert code == 1 and "of-another of another" in said, said
    car.sh("rpm -e another; mkdir -p /usr/libexec/ivx/extra; rmdir /usr/libexec/ivx/extra/lib /usr/libexec/ivx/extra")
    assert car.one("plugin @extra-taken")[0] == 0 and car.has() == all_of("1") | {"extra": "1.1.0"}, car.said


def plugin_persona(car):
    """somebody who stands in for Nina: files alone, laid, exchanged and taken out as any plugin, and nobody is made for her; what is more than files is refused by its name"""
    who, first = (car.at / "passwd").read_text(), car.has()
    for v in ("1.0.0", "1.1.0"):
        assert car.one("plugin @ada" + v)[0] == 0 and car.has() == first | {"persona-ada": v}, car.said
    assert (car.at / "share-ivx/plugins/persona-ada/persona.md").is_file()
    assert "persona-ada" not in (car.at / "passwd").read_text() and not (car.at / "var/lib/ivx-plugin-state/persona-ada").exists(), car.said
    assert car.mender("2") and car.has() == all_of("2") | {"persona-ada": "1.1.0"} and "persona-ada" not in (car.at / "passwd").read_text(), car.said
    assert car.one("remove persona-ada")[0] == 0 and car.has() == all_of("2") and not (car.at / "share-ivx/plugins/persona-ada").exists(), car.said
    assert car.one("plugin @persona-" + "a" * 28)[0] == 0 and car.one("remove persona-" + "a" * 28)[0] == 0, "a name too long for a user, which she has not: " + car.said
    assert who.count("persona") == 0
    for case, (_, why) in car.shop.nobodys.items():
        code, _, said = car.one("plugin @ada-" + case)
        assert code == 1 and "may not have" in said and why in said and car.has() == all_of("2"), (case, why, code, said)


def plugin_bad(car):
    """one that does not run, and one that rpm cannot lay: the car is as it was, its older way back too"""
    assert car.mender("2")
    untouched_two = (["b2", "b1"], False, ["b1", "b2"])
    code, _, said = car.one("plugin @bad2")
    assert code == 1 and "does not run: the car is as it was" in said and car.has() == all_of("2") and car.state() == untouched_two, (said, car.state())
    (car.at / "libexec/ivx/go/go/x").mkdir(parents=True)     # rpm finds it only when it lays the program
    code, _, said = car.one("plugin @fails2")
    (car.at / "libexec/ivx/go/go/x").rmdir()
    (car.at / "libexec/ivx/go/go").rmdir()
    if (car.at / "libexec/ivx/go").exists():
        (car.at / "libexec/ivx/go").rmdir()
    assert code == 1 and "could not be laid: the car is as it was" in said and car.has() == all_of("2") and car.state() == untouched_two, (said, car.state())


def plugin_with_unit(car):
    """one whose process is a unit of its own, which the bundle brought: its next version alone is started, one that ends again and again is not kept, and it is stopped when a bundle takes it out"""
    on(car, "own")
    stopped, runs = car.at / "var/play/stopped", car.at / "var/play/ivx-plugin-own.service"
    assert car.one("plugin @own1.2.0")[0] == 0 and car.has()["own"] == "1.2.0" and car.has()["ivx-own-unit"] == "1" and int(runs.read_text()) == 1, car.said
    assert car.one("mine")[1] == "changed own 1.2.0\n" and "start ivx-plugin-own.path" in (car.at / "var/play/begun").read_text()
    code, _, said = car.one("plugin @own1.3.0")
    assert code == 1 and "does not run: the car is as it was" in said and car.has()["own"] == "1.2.0" and not stopped.exists(), said
    assert car.one("plugin @own1.2.0")[0] == 0 and not stopped.exists(), car.said
    on(car, "own")
    assert car.mender("ownless") and "own" not in car.has() and "ivx-own-unit" not in car.has(), car.said
    assert sorted(set(stopped.read_text().split())) == ["ivx-plugin-own.path", "ivx-plugin-own.service"]


def plugin_cut(place):
    def case(car):
        """the power goes while a plugin is laid: the car has its bundle again, and takes the plugin the next time"""
        car.one("plugin @chess1.1.0", cut=place)
        assert car.module("resume") == 0 and car.has() == all_of("1") and car.state()[:2] == (["b1", "-"], False), car.said
        assert car.one("plugin @chess1.1.0")[0] == 0 and car.has()["chess"] == "1.1.0", car.said
    return case


def plugin_driving(car):
    """not while the car drives, and it does not wait for the car to stand"""
    (car.at / "var/play/car").write_text("RUNNING\n")
    asked = car.at / "var/play/asked"
    for what in ("plugin @chess1.1.0", "remove radio"):
        asked.write_text("")
        assert car.one(what)[::2] == (1, "only while the car is parked") and asked.read_text() == "x\n", car.said
    untouched(car)


def plugin_busy(car):
    """one at a time, a bundle among them; `mine` only reads"""
    r = car.sh("exec 8>/var/lib/ivx/bundles/.lock; flock 8; ivx-bundle plugin /shop/single/chess1.1.0.mender; echo $?; ivx-bundle remove radio; echo $?; ivx-bundle mine; echo $?")
    assert r.stdout.split() == ["1", "1", "0"] and r.stderr.count("an update is being laid") == 2, car.said
    car.sh("echo 'b1 b2' > /var/lib/ivx/bundles/mark")
    assert car.one("plugin @chess1.1.0")[::2] == (1, "an update is being laid") == car.one("remove radio")[::2]
    (car.at / "var/lib/ivx/bundles/mark").unlink()
    untouched(car)


def plugin_waited_for(car):
    """a bundle from the server waits until the plugin is laid"""
    car.sh("rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/2 /var/work/files")
    r = car.sh("exec 8>/var/lib/ivx/bundles/.lock; flock 8; (ivx-bundle ArtifactInstall /var/work; echo $? > /var/play/ended) 8>&- &"
               " until grep -q -e '^-w ' /var/play/flock || [ -s /var/play/ended ]; do /usr/bin/sleep 0.05; done; echo first; exec 8>&-; wait; exit $(cat /var/play/ended)")
    assert r.returncode == 0 and "first" in r.stdout.split("it took")[0], car.said


def plugin_cleanup(car):
    """the end of an update clears nothing away that a plugin is being put together from; without one it does"""
    r = car.sh("mkdir -p /var/work /var/lib/ivx/bundles/.new; exec 8>/var/lib/ivx/bundles/.lock; flock 8; ivx-bundle Cleanup /var/work; echo $?;"
               " test -d /var/lib/ivx/bundles/.new; echo $?; exec 8>&-; ivx-bundle Cleanup /var/work; test -d /var/lib/ivx/bundles/.new; echo $?")
    assert r.stdout.split() == ["0", "0", "1"], car.said
    untouched(car)


def server_writes_no_own(car):
    """a bundle from a server that says what a person changed"""
    car.sh("rm -rf /var/work; mkdir -p /var/work; cp -r /shop/bundles/2 /var/work/files; echo 'own added chess 1.1.0' >> /var/work/files/bundle")
    assert not car.go_on() and "what only a car writes" in car.said, car.said
    untouched(car)


def remove_refused(car):
    """what belongs to the car, what is not there, and no name"""
    (car.at / "share-ivx/plugins/radio/plugin.yaml").open("a").write("removable: false\n")
    for name, why in {"radio": "belongs to the car", "chess": "not in this car", "../radio": "no plugin's name", "''": "no plugin's name", "nina-car-core": "not in this car"}.items():
        code, _, said = car.one("remove " + name)
        assert code == 1 and why in said, (name, said)
    untouched(car)


SWITCHED = "var/lib/ivx/switched-off"


def groups_of(car):
    """The files that the supervisor has, and those put aside"""
    return {f.stem for f in (car.at / "theia/tree.d").glob("*.json")}, {f.stem for f in (car.at / "theia/tree.off").glob("*/*.json")}


def switched_off(car):
    """a plugin is switched off: written down, IVI Core reads it, and its group is no longer in the supervisor's folder; it stays installed; on again all of that comes back; neither waits for the car to stand"""
    told, starts = with_door(car)
    assert car.one("plugin @chess1.1.0")[0] == 0
    first, has, off, tree = starts(), car.has(), car.at / SWITCHED, car.at / "var/play/tree"
    (car.at / "var/play/car").write_text("RUNNING\n")
    all_groups = groups_of(car)[0]
    told()
    for _ in range(2):      # a second time it is so already
        assert car.one("off chess")[0] == 0 and off.read_text() == "chess\n" and groups_of(car) == (all_groups - {"ivx-chess"}, {"ivx-chess"}) and car.has() == has, car.said
        assert tree.read_text().splitlines()[-1] == "reload" and off.stat().st_mode & 0o777 == 0o644
    assert told() == ["replace chess lies before"] and starts() == first and car.one("mine")[1] == "added chess 1.1.0\n", car.said
    assert car.one("off radio")[0] == 0 and off.read_text() == "chess\nradio\n" and groups_of(car)[1] == {"ivx-chess", "ivx-plugin-radio"}, car.said
    told()
    for _ in range(2):
        assert car.one("on chess")[0] == 0 and off.read_text() == "radio\n" and groups_of(car)[1] == {"ivx-plugin-radio"} and "ivx-chess" in groups_of(car)[0], car.said
    assert told() == ["replace chess lies before"] and car.one("on radio")[0] == 0 and groups_of(car) == (all_groups, set()) and off.read_text() == "" and starts() == first and car.has() == has, car.said


def switch_refused(car):
    """what belongs to the car, what is not there and no name; while something is laid; and when IVI Core or the supervisor does not take it, it is as it was, with their reason"""
    told, _ = with_door(car)
    all_groups = groups_of(car)[0]
    (car.at / "share-ivx/plugins/news/plugin.yaml").open("a").write("removable: false\n")
    for word in ("off", "on"):
        for name, why in {"news": "belongs to the car", "chess": "not in this car", "../radio": "no plugin's name", "''": "no plugin's name", "nina-car-core": "not in this car"}.items():
            code, _, said = car.one(f"{word} {name}")
            assert code == 1 and why in said, (name, said)
    r = car.sh("exec 8>/var/lib/ivx/bundles/.lock; flock 8; ivx-bundle off radio; echo $?")
    assert r.stdout.split() == ["1"] and "an update is being laid" in r.stderr, car.said
    r = car.sh("touch /var/lib/ivx/bundles/mark; ivx-bundle off radio; echo $?; rm /var/lib/ivx/bundles/mark")
    assert r.stdout.split() == ["1"] and "an update is being laid" in r.stderr, car.said
    assert not (car.at / SWITCHED).exists() and told() == []
    (car.at / "var/play/live-refuses").write_text("x\n")
    assert car.one("off radio")[::2] == (1, "radio cannot be switched off: refused") and groups_of(car) == (all_groups, set()) and (car.at / SWITCHED).read_text() == "", car.said
    assert car.one("off radio")[0] == 0, car.said
    (car.at / "var/play/live-refuses").write_text("x\n")
    assert car.one("on radio")[::2] == (1, "radio cannot be switched on: refused") and groups_of(car)[1] == {"ivx-plugin-radio"} and (car.at / SWITCHED).read_text() == "radio\n", car.said
    (car.at / "var/play/tree-refuses").write_text("")
    told()
    assert car.one("on radio")[::2] == (1, "radio cannot be switched on: Theia's supervisor does not take it") and groups_of(car)[1] == {"ivx-plugin-radio"}, car.said
    assert told() == ["replace radio lies before"] * 2 and (car.at / SWITCHED).read_text() == "radio\n", car.said


def switched_off_update(car):
    """what is switched off stays off through its own next version, a new bundle and the way back from one, and is no reason to refuse them; removed and put in again it is on"""
    told, _ = with_door(car)
    assert car.one("plugin @chess1.1.0")[0] == 0 and car.one("off chess")[0] == 0 and car.one("off radio")[0] == 0, car.said
    told()
    aside = car.at / "theia/tree.off/chess/ivx-chess.json"
    aside.write_text("old")
    assert car.one("plugin @chess1.2.0")[0] == 0 and car.has()["chess"] == "1.2.0" and "ivx-chess" not in groups_of(car)[0] and aside.read_text() != "old", car.said
    assert "ivx-chess" not in (car.at / "var/play/tree").read_text() and told() == ["replace chess lies before"], car.said
    told()
    assert car.one("remove chess")[0] == 0 and "chess" not in car.has() and (car.at / SWITCHED).read_text() == "radio\n" and groups_of(car)[1] == {"ivx-plugin-radio"}, car.said
    (car.at / SWITCHED).write_text("chess\nradio\n")       # as when a bundle took it out
    assert car.one("plugin @chess1.2.0")[0] == 0 and "ivx-chess" in groups_of(car)[0] and "ivx-plugin-radio" not in groups_of(car)[0] and (car.at / SWITCHED).read_text() == "radio\n", car.said
    assert car.mender("2") and car.has()["radio"] == "2" and groups_of(car)[1] == {"ivx-plugin-radio"} and "ivx-plugin-radio" not in groups_of(car)[0], car.said
    asked = (car.at / "var/play/tree").read_text()
    assert "ivx-plugin-radio" not in asked and "--check ivx-plugin-news" in asked, car.said


def switched_off_back(car):
    """the way back from a bundle that is not good: off as before"""
    assert car.one("off radio")[0] == 0, car.said
    assert not car.mender("6") and "$ ivx-bundle ArtifactRollback" in car.said and "laying b1 again" in car.said and car.has() == all_of("1") and groups_of(car)[1] == {"ivx-plugin-radio"} and "ivx-plugin-radio" not in groups_of(car)[0], car.said


def switched_off_log(car):
    """the next version of one that is off is given its log too, and is put aside with it"""
    (car.at / "etc/plugin-logs").write_text(";max=1M;keep=4\n")
    assert car.one("plugin @quiet1.0.0")[0] == 0 and car.one("off quiet")[0] == 0 and car.one("plugin @quiet1.1.0")[0] == 0, car.said
    assert "ivx-quiet" not in groups_of(car)[0] and '"logger"' in (car.at / "theia/tree.off/quiet/ivx-quiet.json").read_text(), car.said
    assert car.one("on quiet")[0] == 0 and '"logger"' in (car.at / "theia/tree.d/ivx-quiet.json").read_text(), car.said


def switched_off_start(car):
    """the car starts, with an image that came and has all of the supervisor's files: what is off is put aside before that starts. A file that is lost or damaged switches nothing off, and what was put aside comes back"""
    assert car.one("off radio")[0] == 0 and car.one("off news")[0] == 0, car.said
    all_groups, off = set.union(*groups_of(car)), car.at / SWITCHED
    for f in (car.at / "theia/tree.off").glob("*/*.json"):
        f.rename(car.at / "theia/tree.d" / f.name)
    for d in (car.at / "theia/tree.off").iterdir():
        d.rmdir()
    (car.at / "theia/tree.off").rmdir()
    assert car.module("resume") == 0 and groups_of(car) == (all_groups - {"ivx-plugin-radio", "ivx-plugin-news"}, {"ivx-plugin-radio", "ivx-plugin-news"}), car.said
    off.write_bytes(b"\0\xff\xfe/etc\n../news\nradio news\nno-such\nradio\nnews")     # its last line is whole, though without its end
    assert car.module("resume") == 0 and groups_of(car)[1] == {"ivx-plugin-radio", "ivx-plugin-news"}, car.said
    off.write_bytes(b"\0\xff\xfe/etc\n../news\nradio news\nno-such\nradio\nne")
    assert car.module("resume") == 0 and groups_of(car) == (all_groups - {"ivx-plugin-radio"}, {"ivx-plugin-radio"}), car.said
    with (car.at / "share-ivx/plugins/radio/plugin.yaml").open("a") as f:      # it belongs to the car from this version on
        f.write("removable: false\n")
    assert car.module("resume") == 0 and groups_of(car) == (all_groups, set()), car.said
    off.unlink()
    assert car.one("off news")[0] == 0
    off.unlink()
    assert car.module("resume") == 0 and groups_of(car) == (all_groups, set()), car.said
    unit_ = (FILES / "ivx-bundle-resume.service").read_text()
    assert "=|/var/lib/ivx/switched-off" in unit_ and "=|/usr/lib/theia/tree.off" in unit_ and "=|/var/lib/ivx/bundles/mark" in unit_ and "Before=" in unit_ and "theia-supervisor.service" in unit_


def switched_off_person(car):
    """somebody who stands in for Nina is switched off and on too: that is written down and IVI Core reads it; the supervisor and systemd, which know nothing of such a one, are not asked; her next version and a new bundle leave her off"""
    told, starts = with_door(car)
    assert car.one("plugin @ada1.0.0")[0] == 0, car.said
    has, who, first, off, tree = car.has(), (car.at / "passwd").read_text(), starts(), car.at / SWITCHED, car.at / "var/play/tree"
    (car.at / "var/play/tree-refuses").write_text("")
    told()
    all_groups = groups_of(car)
    for word, says in (("off", "persona-ada\n"), ("on", ""), ("off", "persona-ada\n")):
        assert car.one(word + " persona-ada")[:2] == (0, f"ivx-bundle: persona-ada is switched {word}\n") and off.read_text() == says and tree.read_text() == "", car.said
        assert told() == ["replace persona-ada lies before"] and groups_of(car) == all_groups and car.has() == has and starts() == first, car.said
    (car.at / "var/play/tree-refuses").unlink()
    assert car.one("plugin @ada1.1.0")[0] == 0 and car.has() == has | {"persona-ada": "1.1.0"} and off.read_text() == "persona-ada\n", car.said
    assert car.mender("2") and car.has() == all_of("2") | {"persona-ada": "1.1.0"} and off.read_text() == "persona-ada\n" and (car.at / "passwd").read_text() == who, car.said
    assert car.one("remove persona-ada")[0] == 0 and off.read_text() == "" and not (car.at / "share-ivx/plugins/persona-ada").exists(), car.said


def switched_off_unit(car):
    """one whose system part is a unit: that is ended and masked for this run of the car, and at its next start before it runs; on again it starts"""
    assert car.mender("system"), car.said
    play = car.at / "var/play"
    lines = lambda f: (play / f).read_text().split("\n")[:-1] if (play / f).exists() else []  # noqa: E731
    assert car.one("off radio")[0] == 0 and lines("masks") == ["mask --runtime ivx-radio-system.service"] and lines("stopped") == ["ivx-radio-system.service"], car.said
    assert car.module("resume") == 0 and lines("masks") == ["mask --runtime ivx-radio-system.service"] * 2, car.said
    assert "start ivx-radio-system.service" not in lines("begun")
    assert car.one("on radio")[0] == 0 and lines("masks")[-1] == "unmask --runtime ivx-radio-system.service" and "start ivx-radio-system.service" in lines("begun"), car.said


def switched_off_no_door(car):
    """a view that keeps a library in the System UI, or a System UI without the door: that alone starts anew, and reads what is off"""
    starts = lambda: int((car.at / "var/play/ivx-system-ui.service").read_text())  # noqa: E731
    first = starts()
    assert car.one("off radio")[0] == 0 and starts() == first + 1, car.said
    with_door(car)
    (car.at / "var/play/live-keeps").write_text("")
    assert car.one("on radio")[0] == 0 and starts() == first + 2, car.said


def plugin_no_way_back(car):
    """a car whose own bundle is not whole, or that has another package than its bundle"""
    car.sh("rpm -U --nodeps --force /shop/one/rpms/noarch/ivx-plugin-radio-1.1.0-r0.noarch.rpm")
    assert "another ivx-plugin-radio" in car.one("plugin @chess1.1.0")[2], car.said
    car.sh("rm /var/lib/ivx/bundles/b1/ivx-plugin-news*")
    assert "no bundle of its own" in car.one("plugin @chess1.1.0")[2], car.said
    assert "chess" not in car.has() and car.state() == ONE


def tells_waiting(car):
    """while it waits for the car to be parked it says so, again and again, and no more when it goes on"""
    at = heard(car)
    (car.at / "var/play/car").write_text("DRIVING\n")
    assert not car.mender("2")
    said, waits = at.read_text().splitlines(), "installing|waiting for the car to be parked|"
    assert said[:5] == ["installing|", waits, waits, waits, "failed|not now: the car was not parked|"], said       # for 30 s, each 10 s, by the car's clock
    at.unlink()
    (car.at / "var/play/asked").unlink()
    (car.at / "var/play/car").write_text("later\n")
    assert car.mender("2")
    said = at.read_text().splitlines()
    assert said[:4] == ["installing|", waits, "installing|", "done|||"], said
    at.unlink()
    (car.at / "var/play/car").write_text("PARKED\n")
    assert car.mender("more") and waits not in at.read_text()


def tells(car):
    """each state of Mender's is told to the person who started it, with the first reason; the marketplace's ways are not"""
    at = heard(car)

    def told(bundle):
        at.unlink(missing_ok=True)
        car.sh(f"rm -rf /var/work; mkdir -p /var/work/header; cp -r /shop/bundles/{bundle} /var/work/files; printf car-{bundle} > /var/work/header/artifact_name")
        assert car.module("Download") == 0
        car.go_on()
        return at.read_text().splitlines()

    over = "over|the update ended before it was in place|"
    assert told("2") == ["downloading|", "installing|", "done||car-2|", over], at.read_text()
    said = told("2")
    assert said == ["downloading|", "installing|", "failed|b2 is what runs|", over], said
    said = told("3")
    assert said[:2] == ["downloading|", "installing|"] and said[2].startswith("failed|b3 is not good") and said[3:] == ["back|the update was taken back|", over], said
    at.unlink()
    assert car.one("remove news")[0] == 0 and car.one("remove news")[0] == 1 and not at.exists(), "a plugin alone"
    car.sh("mkdir -p /run/ivx-update; touch /run/ivx-update/go; ivx-bundle Cleanup /var/work; [ ! -e /run/ivx-update/go ]")
    assert car.said.rstrip().endswith("-> 0"), "the agreement is left"


# ---- the image's six that a bundle may bring ------------------------------------------

def theia_starts(car):
    return int((car.at / "var/play/theia").read_text())


def current(car):
    return os.readlink(car.at / "opt/theia/current")


NEW_THEIA = {**AS_IMAGE, "theia-runtime": "0.4.0", "theia-services": "0.4.0"}


def as_before(car):
    assert car.has() == all_of("1") and car.image == AS_IMAGE and car.state() == ONE and car.rolled == 0, (car.has(), car.image, car.state(), car.rolled)


def theia_forth(car):
    """a bundle brings another Theia: its supervisor starts anew once, and not for a bundle that has the same; without it no bundle goes in any more; back after a commit"""
    was = theia_starts(car)
    assert car.mender("theia") and car.has() == all_of("2") and car.image == NEW_THEIA and theia_starts(car) == was + 1, car.image
    assert "Theia runs anew: 2 of its programs" in car.said
    assert not car.mender("theialess") and "no new version of" in car.said and "theia-runtime" in car.said.split("no new version of")[1].split("\n")[0]
    assert car.mender("theiaagain") and car.has() == all_of("7") and theia_starts(car) == was + 1
    assert car.module("ArtifactRollback") == 0 and car.has() == all_of("2") and car.image == NEW_THEIA and theia_starts(car) == was + 1


def theia_first_back(car):
    """the first bundle with a Theia is taken back after its commit: the image's own files are laid"""
    was = theia_starts(car)
    assert car.mender("theia")
    car.rolled = car.module("ArtifactRollback")
    car.module("Cleanup")
    as_before(car)
    assert theia_starts(car) == was + 2


def theia_does_not_run(car):
    """a Theia of which a program is missing, or does not stay: the former one, and its supervisor anew"""
    for k in ("bad", "flaps"):
        car.stable, car.said, was = int(k == "flaps"), "", theia_starts(car)
        assert not car.mender("theia" + k) and "does not run: Theia" in car.said, car.said
        as_before(car)
        assert theia_starts(car) >= was + 2
    assert "Theia does not run: it does not stay" in car.said


def theia_idle(car):
    """a program of Theia's that did not run before, com without a certificate, is not looked at; one that did is"""
    (car.at / "var/play/no-certificate").touch()
    assert not car.mender("theia") and "Theia does not run: com" in car.said
    assert car.rolled == 1 and "is not good either" in car.said, "com runs no more in the former one either, and that is said"
    car.rolled = 0
    as_before(car)
    car.sh("systemctl restart theia-supervisor.service")
    assert car.mender("theia") and "Theia's com did not run before" in car.said


def theia_release(car):
    """a release that came by theia-release does not stand before the bundle's; the way back puts it as it was"""
    release = car.at / "opt/theia/releases/0.3.9"
    (release / "config").mkdir(parents=True)
    shutil.copy(car.at / "opt/theia/config/executor.json", release / "config")
    car.sh("ln -sfn releases/0.3.9 /opt/theia/current")
    assert car.mender("2") and current(car) == "releases/0.3.9", "a bundle without Theia does not touch it"
    assert car.mender("1") and not car.mender("theiabad") and current(car) == "releases/0.3.9", current(car)
    assert car.mender("theia") and current(car) == "releases/runtime-0.3.3", current(car)


def theia_word(car):
    """what the list says of Theia is held against the one that it brings"""
    assert not car.mender("theiawrong") and "built for theia 0.3.3, this car has 0.4.0" in car.said
    untouched(car)


def rig_forth(car):
    """another theia-rig: laid, its supervisor anew, and back; one that opens com in any way is refused before anything is changed"""
    for k, (_, word) in OPEN.items():
        car.said = ""
        assert not car.mender("rig" + k) and "its theia-rig opens com" in car.said and word in car.said, (k, car.said)
        untouched(car)
    was = theia_starts(car)
    assert car.mender("rignew") and car.image == {**AS_IMAGE, "theia-rig": "2"} and theia_starts(car) == was + 1, car.said
    car.rolled = car.module("ArtifactRollback")
    car.module("Cleanup")
    as_before(car)


def theia_nothing(car):
    """a car with nothing gets a bundle with a Theia; the way back leaves it nothing but the image's own"""
    empty(car)
    assert not car.mender("theiabad") and car.rolled == 0
    is_empty(car)
    assert car.image == AS_IMAGE
    assert car.mender("theia") and car.has() == all_of("2") and car.image == NEW_THEIA


def five_digest(car):
    """the base is the same one with a bundle that brings some of the six"""
    base = lambda: [x for x in car.sh("ivx-bundle report").stdout.splitlines() if x.startswith("ivx_base_digest=")]  # noqa: E731
    was = base()
    assert was and car.mender("theia") and base() == was, (was, base())


def five_kept(car):
    """one that the image does not keep, or not as it is there: refused, for nothing could be laid on the way back"""
    kept = car.at / "share-ivx/image-packages/theia-runtime.rpm"
    shutil.copy(car.shop.rpm["theia-runtime-new"], kept)
    assert not car.mender("theia") and "beside it the car has theia-runtime" in car.said
    kept.unlink()
    assert not car.mender("theia")
    untouched(car)


def five_station(car):
    """the station says yes to a bundle with a Theia, though it has not the image's files, and refuses one without it afterwards"""
    empty(car)
    s = Station(car, ("theia", "theialess", "theiaagain"))
    assert s.says("theia")[0] == 0 and car.mender("theia") and s.says("theiaagain")[0] == 0, car.said
    assert s.says("theialess")[0] == 1


def station_as_image(car):
    """a car whose bundle brought one of the image's own packages just as it was there: the station still has an answer for the next one"""
    empty(car)
    s = Station(car, ("wayas", "way2"))
    assert s.says("wayas")[0] == 0 and car.mender("wayas") and car.image == AS_IMAGE, car.said
    (car.at / "var/play/car").write_text("PARKED\n")
    assert s.says("way2")[0] == 0 and car.mender("way2") and car.image["connman"] == "2", car.said


def net(car):
    """another Tailscale runs, joined or not; one that does not run goes back alone with its bundle; Theia is not touched"""
    was = theia_starts(car)
    assert not car.mender("net3") and "tailscaled.service" in car.said.split("does not run:")[1].split("\n")[0], car.said
    as_before(car)
    assert car.mender("net2") and car.has() == all_of("2") and car.image == {**AS_IMAGE, "tailscale": "2"} and theia_starts(car) == was


def connman_starts(car):
    f = car.at / "var/play/connman.service"
    return int(f.read_text()) if f.exists() else 0


def way_out(car):
    """another connman starts anew, and the car's way out has to be there again: the default route and the station's answer; else the bundle goes back, with its connman"""
    was = theia_starts(car)
    for v, less in (("3", " connman"), ("4", " route"), ("5", " station"), ("7", " station"), ("9", " route")):
        n = connman_starts(car)
        assert not car.mender("way" + v) and f"not there again after 5 s:{less}\n" in car.said and "does not run: connman" in car.said, car.said
        as_before(car)
        assert connman_starts(car) == n + 2, "once with the new one, once with the former"
        assert (car.at / "var/play/way").read_text().split() == ["1", "good"]
    n = connman_starts(car)
    assert car.mender("way2") and car.has() == all_of("2") and car.image == {**AS_IMAGE, "connman": "2"} and theia_starts(car) == was, car.said
    assert connman_starts(car) == n + 1 and "until now: route station" in car.said


def way_last(car):
    """connman's own last default, on a cable that leads nowhere, is no way out: neither before nor after"""
    (car.at / "var/play/last-route").touch()
    assert not car.mender("way4") and "again after 5 s: route\n" in car.said and "until now: route station" in car.said, car.said
    as_before(car)
    (car.at / "var/play/offline").touch()
    assert car.mender("way4") and "until now: none" in car.said, car.said


def way_later(car):
    """a way out that needs a while is waited for"""
    assert car.mender("way6") and car.image["connman"] == "6", car.said


def way_falls(car):
    """a way out that is there at first, left from the connman before, and then goes: it is looked at once more when all runs"""
    assert not car.mender("way8") and "there again after 5 s: route" in car.said and "its" not in car.said.split("does not run:")[1].split("\n")[0], car.said
    as_before(car)


def way_settings(car):
    """connman's settings alone: it starts anew with them"""
    n = connman_starts(car)
    assert car.mender("wayset") and car.image["connman-conf"] == "2" and connman_starts(car) == n + 1, car.said


def way_offline(car):
    """a car that had no way out before is not asked for one; its connman has to run all the same"""
    (car.at / "var/play/offline").touch()
    assert not car.mender("way3") and "after 5 s: connman\n" in car.said, car.said
    as_before(car)
    assert car.mender("way4") and car.image["connman"] == "4" and "until now: none" in car.said, car.said


def way_untouched(car):
    """a bundle without another connman does not start it, and asks nothing of the way out"""
    n = connman_starts(car)
    assert car.mender("2") and connman_starts(car) == n and not (car.at / "var/play/station").exists(), car.said


def safe_zone(car):
    """other programs of the security zone: they have to take the car's certificate, what waits for one waits anew, and nothing else of theirs starts"""
    was = theia_starts(car)
    assert not car.mender("safe3") and "3 looks" in car.said and "certificate: ivx-zone" in car.said, car.said
    as_before(car)
    for f in ("begun", "stopped"):
        (car.at / "var/play" / f).unlink(missing_ok=True)
    assert car.mender("safe2") and car.has() == all_of("2") and car.image == {**AS_IMAGE, "ivx-zone": "2"} and theia_starts(car) == was, car.said
    assert "2 looks" in car.said and "try-restart ivx-zone-theia-cert.path" in (car.at / "var/play/begun").read_text().splitlines()
    assert "ivx-zone-theia-cert.service" in (car.at / "var/play/stopped").read_text().splitlines(), "it remains from the start, and looks at no new one"


def safe_zone_unkept(car):
    """an image from before the zone was on the list keeps no file of it: another is refused; the very same one goes in and is the image's from then on"""
    kept = car.at / "share-ivx/image-packages/ivx-zone.rpm"
    kept.unlink()
    assert not car.mender("safe2") and "beside it the car has ivx-zone" in car.said, car.said
    untouched(car)
    assert not kept.exists()
    assert car.mender("safe1") and car.has() and car.image == AS_IMAGE and kept.read_bytes() == car.shop.rpm["image-ivx-zone"].read_bytes(), car.said
    assert not car.mender("safe3") and car.rolled == 0 and car.has() and car.image == AS_IMAGE, car.said
    assert car.mender("safe2") and car.has() and car.image == {**AS_IMAGE, "ivx-zone": "2"}, car.said


def module_itself(car):
    """the module lays its successor, which commits; the successor lays the older one again, and takes back what it did"""
    car.by = LAID
    assert car.mender("module2") and car.has() == all_of("2") and car.image["ivx-update-modules"] == "2", car.said
    assert "from here on" in car.said and "more x" in (car.at / "var/lib/ivx/bundles/state").read_text(), "the later one did not commit"
    assert car.mender("moduleback") and car.has() == all_of("7") and car.image["ivx-update-modules"] == "1" and "more x" not in (car.at / "var/lib/ivx/bundles/state").read_text()
    assert car.module("ArtifactRollback") == 0 and car.has() == all_of("2") and car.image["ivx-update-modules"] == "2"


def module_bad(car):
    """a module that ends, that cannot be read, or that reads the mark in another way: the former one again, by the one that runs"""
    car.by = LAID
    for v in "534":                 # the last one first: each way back lays the image's own module, and a control's is gone with it
        car.said = ""
        assert not car.mender("module" + v) and "the new update module does not answer" in car.said, (v, car.said)
        as_before(car)
        assert (car.at / "modules/ivx-bundle").read_text() == MODULE + "\n"


def module_cut(place, by):
    def case(car):
        car.by = LAID
        assert car.mender("module2", cut=place) is None
        is_ = (car.at / "modules/ivx-bundle").read_text()
        assert ("# later" in is_[:40]) == (by == "later"), "another version goes on than this case is for"
        code, half = car.starts()
        assert code == 0 and half == all_of("1"), (code, half)
        if by == "later":                   # it wrote more into the state, which nobody minds
            state = car.at / "var/lib/ivx/bundles/state"
            assert "more x" in state.read_text()
            state.write_text(state.read_text().replace("more x\n", ""))
        as_before(car)
        assert car.mender("module2") and car.image["ivx-update-modules"] == "2"
    case.__doc__ = f"the power goes while the module lays its successor ({place}): the {by} one takes it back"
    return case


def module_reads(car):
    """what the later module wrote is read by this one: a mark and a state with more in them"""
    at = car.at / "var/lib/ivx/bundles"
    assert car.mender("more")      # it has a package more, which goes only if its name is read right
    (at / "state").write_text("current b1\nformer -\nmore x\n")
    (at / "mark").write_text("b1 bmore more\nand more\n")
    assert car.module("resume") == 0
    car.module("Cleanup")
    car.rolled = 0
    as_before(car)


def theia_cut(place):
    def case(car):
        assert car.mender("theia", cut=place) is None
        code, half = car.starts()
        assert code == 0 and half == all_of("1"), (code, half)
        as_before(car)
        assert car.mender("theia") and car.image == NEW_THEIA
    case.__doc__ = f"the power goes at {place}, in a bundle with a Theia: the image's own again"
    return case



CASES = {f.__name__: f for f in (station_as_image, plugin_rights, plugin_rights_kept, older_refused, older_by_bundle, other_make, asked_for, person_other_qt, log_given, log_none, theia_forth, theia_first_back, theia_does_not_run, theia_idle, theia_release, theia_word, rig_forth, theia_nothing, five_digest, five_kept, five_station, net, way_out, way_last, way_later, way_falls, way_settings, way_offline, way_untouched, safe_zone, safe_zone_unkept, module_itself, module_bad, module_reads, tells, tells_waiting, list_after_gone, plugin_alone, plugin_leaves_the_rest, plugin_live, plugin_live_refused, plugin_live_keeps, own_user, own_users, little_room, little_room_back, spoiled_former, plugin_of_bundle, plugin_refused, plugin_spare_key, plugin_own_only, plugin_persona, plugin_bad, plugin_driving, plugin_busy, plugin_waited_for, plugin_cleanup, plugin_with_unit, server_writes_no_own, remove_refused, switched_off, switch_refused, switched_off_update, switched_off_back, switched_off_log, switched_off_start, switched_off_person, switched_off_unit, switched_off_no_door, plugin_no_way_back, keeps_falling, waits_for_a_path, env_file, config_good, config_only, config_kind, config_not_data, config_not_taken, config_no_applier, config_other_target, good, apart, gives_up, bare, nothing, nothing_after_commit, nothing_driving, nothing_but, nothing_rights, sync_script, station, station_config, station_not_known, older, lacks, lacks_back, not_parked, once, sound, partial, partial_bad, partial_elsewhere, partial_torn, partial_less, library_goes, library_needed, beside, parked_later, call_waited_for, call_not_over, call_and_driving, call_market, call_no_ofono, call_not_on_the_way_back, call_cut, alone, persons, persons_cut, stray, mixed, theia, qt, rights, rights_back, rights_gone, token_staging, vehicle_key_comes, vehicle_key_back, vehicle_key_stray, vehicle_key_interrupted, vehicle_key_absent, vehicle_key_diagnostic, vehicle_key_encoding, vehicle_key_fails, not_its_own, provided, helper, helper_token, set_package, system_part, person_kept, person_partial, person_partial_lays, person_gone, person_lets_go, person_partial_elsewhere, person_partial_out, person_newer, person_not_kept, plus, person_clash, person_does_not_run, person_cut, new_domain, no_plugin, no_key, wrong_clock, damaged, no_way_back, spoiled_way_back, does_not_run, slow, when_asked, broken, life_before, new_plugin_back,
                                 kept, rolled_back_after_commit, back_fails, cut_twice, cut_in_commit)}
CASES |= {"cut_" + p.replace("-", "_"): cut(p) for p in ("ivx-system-ui-2", "nina-car-core-2", "ivx-plugin-news-2", "ivx-plugin-maps-2", "start")}
CASES |= {"plugin_cut_" + p.replace("-", "_").replace(".", "_"): plugin_cut(p) for p in ("folders", "start")}
CASES |= {"partial_cut_" + p.replace("-", "_").replace(".", "_"): partial_cut(p) for p in ("ivx-plugin-news-1.1", "start")}
CASES |= {"nothing_cut_" + p.replace("-", "_"): nothing_cut(p) for p in ("ivx-system-ui-2", "ivx-plugin-maps-2", "start")}

CASES |= {"module_cut_old": module_cut("before-module", "same"), "module_cut_new": module_cut("cut-ivx-update-modules-2".removeprefix("cut-"), "later"),
          "theia_cut_runtime": theia_cut("theia-runtime-0.4.0"), "theia_cut_services": theia_cut("theia-services-0.4.0")}

# Each rule taken away: (what is replaced, by what, the case that must see it)
CONTROLS = [
    ("    vehicle_key || return 1\n", "", "vehicle_key_comes"),
    ("vehicle_key || return 1", "vehicle_key || true", "vehicle_key_interrupted"),
    ("        sign=$UNIT_KEY", "        true", "vehicle_key_comes"),
    ('if [ -x "$VEHICLE_KEY" ]; then', 'if [ -s "$UNIT_KEY" ]; then', "vehicle_key_stray"),
    ('printf '"'%s\\n'"' "$has" | grep -q -x -F -e "$asks" || no', "true || no", "plugin_rights"),
    ('has=$(rights_with "$plugin" "$to")', 'has=$(rights_with "$plugin" "")', "plugin_rights"),
    ('[ -z "$ever" ] || ! newer "$ever" "$version" ||', "true ||", "older_refused"),
    ('    had                                     # what is there now', "    :                                     # what is there now", "older_by_bundle"),
    ('    rm -f "$AT/mark"\n    had\n    clean', '    rm -f "$AT/mark"\n    clean', "older_refused"),
    ('    rm -f "$AT/mark" "$AT/.moved"\n    had\n', '    rm -f "$AT/mark" "$AT/.moved"\n', "older_by_bundle"),
    ("sort -k1,1 -k2,2V", "sort -k1,1 -k2,2", "older_refused"),
    ('[ -n "$built" ] || no', "true || no", "other_make"),
    ('[ $# -le 2 ] || [ "$#:$3 ${4:-}" = "4:$plugin $version" ] || no', "true || no", "asked_for"),
    ('[ "$built" = "$has" ] || no', "true || no", "other_make"),
    ('has=$(qt_with "$to")', 'has=$(qt_with "")', "person_other_qt"),
    ('mv "$OFF.new" "$OFF"', 'rm "$OFF.new"', "switched_off"),
    ('its_files "$plugin" | sed -n "s,^$PLUGINS/', 'echo "$PLUGINS/$plugin" | sed -n "s,^$PLUGINS/', "switch_refused"),
    ('! stays_on "$plugin" || no "refused: $plugin belongs to the car"', ":", "switch_refused"),
    ('turned "$was" "" ||', "true ||", "switch_refused"),
    ('[ "$rc" = 0 ] || { bad="Theia\'s supervisor does not take it"; return 1; }', ":", "switch_refused"),
    ('bad="${said#ivx-plugins: replace "$plugin": }"; return 1;', ":;", "switch_refused"),
    ('[ "$1" != "$2" ] && systemctl', "systemctl", "switched_off"),
    ('[ "$1" = on ] || switched || {', "true || {", "switched_off"),
    ('    logged "$1"\n    switched || return 1\n', '    logged "$1"\n', "switched_off_update"),
    ('|| turn "$plugin" on     # new here', "|| true     # new here", "switched_off_update"),
    ('    logged "$1"\n    switched || return 1\n', '    switched || return 1\n    logged "$1"\n', "switched_off_log"),
    ('[ -n "$(ls "$ASIDE"/*/"$g.json" 2>/dev/null)" ] || echo "$g"', 'echo "$g"', "switched_off_update"),
    ('        ! said_off | grep -q -x -F -e "$plugin" || turn "$plugin" on\n    fi', "    fi", "switched_off_update"),
    ('    switched || say "what is switched off may run" >&2', "    :", "switched_off_start"),
    ('&& [ -d "$PLUGINS/$1" ] && ! stays_on "$1"', "", "switched_off_start"),
    ('mv "$f" "$TREE/" || return 1', ":", "switched_off_start"),
    ('systemctl mask --runtime -q "$u" || return 1', ":", "switched_off_unit"),
    ('systemctl unmask --runtime -q "$u" || return 1', ":", "switched_off_unit"),
    ('enabled*) systemctl start "$u" || {', "enabled*) true || {", "switched_off_unit"),
    ('3) systemctl restart ivx-system-ui.service || true ;;', "3) ;;", "switched_off_no_door"),
    ('read -r former name _ < "$AT/mark"\n    if [ "$(in_state', 'read -r former name < "$AT/mark"\n    if [ "$(in_state', "module_reads"),
    ('|| echo "THEIA_COM_INSECURE is named;"', "|| true", "rig_forth"),
    ('|| echo "THEIA_COM_INSECURE is set;"', "|| true", "rig_forth"),
    ('|| echo "THEIA_COM_TLS_REQUIRED is taken away;"', "|| true", "rig_forth"),
    ('select($env.THEIA_COM_TLS_REQUIRED != "1")', "select(false)", "rig_forth"),
    ('select($k != "CA" and', "select(false and", "rig_forth"),
    ('(startswith("/security-zone/") | not)', "false", "rig_forth"),
    ('or contains("..")', "", "rig_forth"),
    ('|| theia_gone || return 0', "|| return 0; return 0", "theia_forth"),
    ('    itself "$name" "$ran" ||', "    true ||", "module_itself"),
    ('&& sh -n "$SELF" &&\n        [ "$("$SELF" SupportsRollback 2>/dev/null)" = Yes ] && "$SELF" report 2>/dev/null | grep -q -x -F -e "ivx_bundle=$2" &&\n        "$SELF" knows "$AT/mark" 2>/dev/null | grep -q -x -F -e "$2 $1"', "", "module_bad"),
    ('"$SELF" knows "$AT/mark" 2>/dev/null | grep -q -x -F -e "$2 $1"', "true", "module_bad"),
    ('[ "$theia_was" = "$(theia_is)" ] || aim_at_own', "true", "theia_release"),
    ("fi && aim_as_before", "fi", "theia_release"),
    ('[ -n "$has" ] || has=$(rpm -q', "has=$(rpm -q", "theia_forth"),
    ('! of_image "$p" || { lacks="$lacks $p"; continue; }', "true", "theia_forth"),
    ('    images=$(of_images "$1" "$2")', "    images=", "theia_first_back"),
    ('images=$(of_images "" "$1")', "images=", "theia_nothing"),
    ('! grep -q -s -x -F -e "$one" "$AT/.idle"', "true", "theia_idle"),
    ('[ -n "$out" ] || [ "$run" != "$stays" ]', '[ -n "$out" ]', "theia_does_not_run"),
    ('echo "$run" | grep -q "^$one " || echo "$one"', "true", "theia_idle"),
    ("""[ "$(rpm -qp --qf '%{SHA256HEADER}' "$kept" 2>/dev/null)" != "$(rpm -q --qf '%{SHA256HEADER}' "$p")" ] || continue""", "continue", "five_kept"),
    ('[ "$STATE" != check ] || continue\n            kept=', "kept=", "five_station"),
    ('[ -e "$kept" ] || kept="$NEW/$(file_of "$NEW" "$p")"', ":", "safe_zone_unkept"),
    ('mv "$IMAGE/.$p" "$IMAGE/$p.rpm" || return 1', ":", "safe_zone_unkept"),
    ('|| sh "$ZONE" theia-look', "|| true", "safe_zone"),
    ("systemctl try-restart ivx-zone-theia-cert.path || true", ":", "safe_zone"),
    ("systemctl stop ivx-zone-theia-cert.service || true", ":", "safe_zone"),
    ('|| $1 == "image" { print', "{ print", "five_digest"),
    ('systemctl restart tailscaled.service || true\n    echo tailscaled.service', ":", "net"),
    ("systemctl restart connman.service || true", ":", "way_out"),
    ('[ "$way_was" != "$(way_is)" ] &&', "", "way_untouched"),
    ("qf '%{SHA256HEADER}\\n' connman connman-conf", "qf '%{SHA256HEADER}\\n' connman", "way_settings"),
    ("systemctl is-active -q connman.service || less=", "true || less=", "way_offline"),
    ("END { exit !leads }' || echo route", "END { exit !leads }' || true", "way_out"),
    ("leads = way || dev !~ /^eth/", "leads = 1", "way_last"),
    ("if (n++ == 0 || m + 0 < low)", "if (way)", "way_out"),
    ("in [234]??) echo station", "in ?*) echo station", "way_out"),
    ('    [ -n "$bad" ] || way_holds || bad=" connman"\n', "", "way_falls"),
    ('[ "$(since_start)" -lt "$way_end" ] ||', "false ||", "way_later"),
    ('tell installing "waiting', ': "waiting', "tells_waiting"),
    ("next=$(($(date +%s) + TELL))", "next=$end", "tells_waiting"),
    ('[ "$next" = 0 ] || tell installing', "true", "tells_waiting"),
    ('[ -n "${trying:-}" ] || tell failed', "tell failed", "person_not_kept"),
    ('[ -n "${trying:-}" ] || tell failed', "true || tell failed", "tells"),
    ('tell done "" "$(cat', ': "$(cat', "tells"),
    ('tell back "the update', ': "the update', "tells"),
    ("Download | Artifact* | Cleanup) ;; *) return 0 ;;", "*) ;;", "tells"),
    ("rm -f /run/ivx-update/go\n", ":\n", "tells"),
    ('[ "${sound_was:-}" = "$(sound)" ] ||', "", "sound"),
    ('[ "${sound_was:-}" = "$(sound)" ] ||', "true ||", "sound"),
    ('[ "${sound_was:-}" = "$(sound)" ] ||', "! files_in \"$1\" | grep -q -E ' (/etc|/usr/share)/(pipewire|wireplumber)/.' ||", "sound"),
    ("""[\\"']*\\([^ \\"'#]*\\).*/""", """\\(.*\\)/""", "person_kept"),
    ("*+*) no", "*+*+*) no", "plus"),
    ('its=$(persons_bad "$AT/$name")', "its=", "person_does_not_run"),
    ('*" $one "*) echo', '*) echo', "person_does_not_run"),
    ('|| note "$name goes back', '|| say "$name goes back', "person_does_not_run"),
    ("    persons_part\n", "", "person_kept"),
    ("'^(theia|qt|from|gone) '", "'^(theia|qt|from) '", "person_gone"),
    ("'^(theia|qt|from|gone) '", "'^(theia|qt|gone) '", "person_partial_lays"),
    ('! grep -q -x -F -e "gone ivx-plugin-$plugin" "$NEW/bundle" ||', "true ||", "person_lets_go"),
    ('"$AT/.new"; bases\'', '"$AT/.new"\'', "plugin_driving"),
    ('grep -q "^base [^ ]* $(basename "$d")\\$"', "false", "person_partial"),
    ('&& [ "${from#* }" = "${base#* }" ]', "&& false", "person_partial"),
    ('&& [ "${from#* }" = "${base#* }" ]', "", "person_partial_elsewhere"),
    ('for_base "${base#* }" "$AT/$now" $out', "true", "person_partial"),
    ('! for_base "${of#* }" "$AT/.out" $there', "false", "person_partial"),
    ('max=([1-9][0-9]?[0-9]?K|([1-9]|1[0-6])M);keep=[0-4]$/', '/', "plugin_own_only"),
    ('|| $i !~ /^(unix|inet|inet6|tipc|netlink)$/', "", "plugin_own_only"),
    ("! grep -q '\"netlink\"' \"$WORK/tmp/its\" ||", "true ||", "plugin_own_only"),
    ('while read -r did plugin version <&3; do', 'while read -r did plugin version <&3; do [ "$did" != removed ] || continue', "person_kept"),
    ('[ "${now%+*}" != "$name" ] || k=${now##*+}', "true", "person_kept"),
    ('[ "${is%+*}" = "$name" ]', '[ "$is" = "$name" ]', "person_kept"),
    ('|| newer "$version" "${is:-0}" || continue', "|| continue", "person_newer"),
    ('|| newer "$version" "${is:-0}" || continue', "|| true", "person_newer"),
    ('            [ -z "$there" ] || newer "$version" "${is:-0}"', '            [ -n "$there" ] || [ "$did" = added ] || continue\n            [ -z "$there" ] || newer "$version" "${is:-0}"', "person_newer"),
    ("grep -q -E '^removable: *false' || { note \"$plugin comes", "grep -q x || { note \"$plugin comes", "person_not_kept"),
    ('        exchange_back "$with"\n', "", "person_not_kept"),
    ("$1 == \"package\" && $NF == f { found = 1 }", "", "person_clash"),
    ('elif why=$( (trying=1; fits) 2>&1); then', "elif true; then", "person_not_kept"),
    ("    if of_system \"$2\"; then\n", "    if false; then\n", "system_part"),
    ("of_system \"$p\" || [ \"$(whose \"$1\"", "[ \"$(whose \"$1\"", "system_part"),
    ("        of_system \"$p\" || [ -n", "        [ -n", "system_part"),
    ("for p in $(names \"$1\"); do ! of_system \"$p\" || [ -n \"$(whose \"$1\" \"$p\")\" ] || echo \"- $p\"; done; ", "", "system_part"),
    ("of_system \"$package\" && [ -z", "false && [ -z", "system_part"),
    ("! of_system \"$package\" || rm -f \"$path\"", "true", "system_part"),
    ('    own_only "$NEW" "$plugin"\n', "", "plugin_own_only"),
    ("--scripts --triggers --filetriggers \"$f\"", "--scripts \"$f\"", "plugin_own_only"),
    ("--triggers --filetriggers \"$f\"", "--triggers \"$f\"", "plugin_own_only"),
    ("--obsoletes --conflicts", "--obsoletes", "plugin_own_only"),
    ("--obsoletes --conflicts", "--conflicts", "plugin_own_only"),
    ('rpm -qp --provides "$f"', 'true --provides "$f"', "plugin_own_only"),
    ('|| { echo "the word $word"; continue; }', "", "plugin_own_only"),
    ('echo "$word, which is of" $of', "true", "plugin_own_only"),
    ('|| { echo "$path, which cannot be read"; continue; }', "", "plugin_own_only"),
    ("*[sStT]* | ?????w*", "?????w*", "plugin_own_only"),
    ("| ?????w* |", "|", "plugin_own_only"),
    ("root:root= | root:root=\\(none\\)) ;;", "*) ;;", "plugin_own_only"),
    ('                *) echo "$path ($perms)" ;;\n', "", "plugin_own_only"),
    ('grep -q -x -E -e "$places|$files"', "true", "plugin_own_only"),
    ("libexec/ivx)/$2(/", "libexec/ivx)/[a-z]*(/", "plugin_own_only"),
    ('[ ! -e "$path" ] || rpm -qf', "true || rpm -qf", "plugin_own_only"),
    ('grep -v -x -F -e "ivx-plugin-$2"', "grep -v x", "plugin_own_only"),
    ("grep -v -x -E -e '(#.*)?'", "grep -v x -e '(#.*)?'", "plugin_own_only"),
    ('order "$2" <', "true <", "plugin_own_only"),
    ('else if (!index(words, " " key " "))', "else if (0)", "plugin_own_only"),
    ('if (index($0, "\\\\"))', "if (0)", "plugin_own_only"),
    ('named++ || after != ":" || $(i + 2) != "ivx-" mine', 'named++ || after != ":"', "plugin_own_only"),
    ('if (after != ":" || $(i + 2) != "ivx-" mine) print "its group: the user"; ', "", "plugin_own_only"),
    ("else if (NR && as != ran)", "else if (0)", "plugin_own_only"),
    ('|| index($(i + 2), "..")', "", "plugin_own_only"),
    ('if (NR && (!named || !ran))', "if (0)", "plugin_own_only"),
    ("| grep -v '^persona-' | sort -u; }", "| sort -u; }", "plugin_persona"),
    ('wrong=$(a_person "$2" || no_user "$2")', 'wrong=$(no_user "$2")', "plugin_persona"),
    ('! a_person "$2" || { places=', "true || { places=", "plugin_persona"),
    ('! a_person "$2" || a_persons "$f" "$2"', "true", "plugin_persona"),
    ("\\1, which can be run/p", "/;d", "plugin_persona"),
    ('-le $((8 << 20)) ] ||', "-ge 0 ] ||", "plugin_persona"),
    ("grep -q -x -E 'kind: *persona *(#.*)?'", "true", "plugin_persona"),
    ("\\1 in its manifest/p", "/;d", "plugin_persona"),
    ('[ -n "$ours" ] ||', "true ||", "plugin_refused"),
    ("for one in release.pem spare.pem; do", "for one in release.pem; do", "plugin_spare_key"),
    ('[ "$(printf \'%s\\n\' "$is" | sed -n \'s/^  - Type: //p\')" = "$2" ] ||', "true ||", "plugin_refused"),
    ('grep -q -x -E -e "$3" ||', "true ||", "plugin_refused"),
    ('[ "$title" = "ivx-plugin-$plugin-$version" ] ||', "true ||", "plugin_refused"),
    ("[ \"$(grep -c '^plugin ' \"$NEW/bundle\")\" = 1 ] ||", "true ||", "plugin_refused"),
    ('|| no "refused: its files are not those of its list"', "|| true", "plugin_refused"),
    ('whole "$AT/.new" || no "refused: the plugin', 'true || no "refused: the plugin', "plugin_refused"),
    ('[ "$(whose "$AT/.new" "$p")" = "$plugin" ] ||', "true ||", "plugin_refused"),
    ('[ "$(version_of "$AT/.new" "$plugin")" = "$version" ] ||', "true ||", "plugin_refused"),
    ('    fits\n    PARKED', '    some=$(parts "$NEW" "$AT/$now" "$NEW")\n    PARKED', "plugin_refused"),
    ("    PARKED=0 ", "    true ", "plugin_driving"),
    ('parked || { [ $? = 2 ] && no "not while a call is on"; no "only', 'true || { [ $? = 2 ] && no "not while a call is on"; no "only', "plugin_driving"),
    ('        back "$ran" "$made" || no "$1 $why, and the way', '        true || no "$1 $why, and the way', "plugin_bad"),
    ('[ "${before:--}" = - ] ||', "true ||", "plugin_bad"),
    ('if ! lay "$AT/$made" "$AT/$ran" "$AT/$made"; then', 'lay "$AT/$made" "$AT/$ran" "$AT/$made" || true; if false; then', "plugin_bad"),
    ('plugin | remove)\n    alone -n || no', "plugin | remove)\n    true || no", "plugin_busy"),
    ('[ ! -f "$AT/mark" ] || no "an update is being laid"\n    now=', 'true\n    now=', "plugin_busy"),
    ('off | on)\n    alone -n || no', "off | on)\n    true || no", "switch_refused"),
    ('[ ! -f "$AT/mark" ] || no "an update is being laid"\n    plugin=', 'true\n    plugin=', "switch_refused"),
    ('alone -w 900 ||', "true ||", "plugin_waited_for"),
    ('grep -q "^$TREE/" || return 0', "true", "switched_off_person"),
    ('alone -n || exit 0', "true", "plugin_cleanup"),
    ('|| systemctl stop "$u" 2>/dev/null', "|| true", "plugin_with_unit"),
    ('|| no "refused: its list has what only a car writes"', "|| true", "server_writes_no_own"),
    ('"$PLUGINS/$plugin/plugin.yaml" || no "refused: $plugin belongs to the car"', '"$PLUGINS/$plugin/plugin.yaml" || true', "remove_refused"),
    ('[ -n "$(of_plugin "$AT/$now" "$plugin")" ] || no', 'true || no', "remove_refused"),
    ('[ -z "$other" ] ||', "true ||", "plugin_no_way_back"),
    ('! grep -q "^own added $plugin " "$AT/$now/bundle" || did=\n', "true\n", "plugin_alone"),
    ('| grep -v "^own [a-z]* $1 "', "", "plugin_alone"),
    ('elif [ -n "$(of_plugin "$AT/$now" "$plugin")" ] && !', "elif false && !", "plugin_of_bundle"),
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
    ("SYSTEMD_OFFLINE=1 rpm -U --oldpackage --replacepkgs --replacefiles $some $images", "rpm -U --oldpackage --replacepkgs --replacefiles $some $images", "once"),
    ('|| systemctl start "$u" || true', "|| true", "once"),
    ('        [ "$STATE" != check ] || was=$(given "$package" "$name")\n', "", "station"),
    ('[ -z "$(not_as "$AT/$now")" ] || of=changed', "true", "station_not_known"),
    ('$1 == "is" && !($2 in of)', '$1 == "is"', "station"),
    ('[ -f "$AT/$2/bundle" ] && take_out "$AT/$2"', "true", "nothing"),
    (' || { [ "$(in_state current)" = nothing ] && theia-state --is RUNNING >/dev/null 2>&1; }', "", "nothing"),
    ('[ "$(in_state current)" = nothing ] && theia-state --is RUNNING', "theia-state --is RUNNING", "nothing"),
    ('[ "$(in_state current)" = nothing ] && [ -z "$(whose "$1" "$package")" ] && [ -s "$KEY" ]', "false", "nothing_rights"),
    ('[ "$(in_state current)" = nothing ] && [ -z "$(whose "$1" "$package")" ] && [ -s "$KEY" ]', '[ "$(in_state current)" = nothing ]', "nothing_rights"),
    ("""        for one in $rights; do rm -f /etc/ivx/vehicle/"$one".token /etc/ivx/vehicle/"$one".scope; done\n""", "", "nothing"),
    ('    [ -z "$folders" ] || systemd-tmpfiles --create $folders || return 1\n', "", "bare"),
    ('|| of=$(plugins_of "$1" "$one")', "|| true", "set_package"),
    ('[ "$one" != "$2" ]; then\n        file=$(list_of "$1" | sed -n "s/^package $2 [^ ]* [^ ]* //p")\n        !', '[ "$one" != "$2" ]; then\n        false &&', "set_package"),
    ("own=$(sed -n 's/^package ivx-vehicle-domains", "own=$(sed -n 's/^none", "new_domain"),
    ('&& index(ids, " " owner[i] " ")) mine = 1', ") mine = 1", "not_its_own"),
    ('&& !index(ids, " " owner[i] " ")) good = 0', "&& 0) good = 0", "not_its_own"),
    ("within(path, domain[i]) || within(domain[i], path)", "within(path, domain[i])", "not_its_own"),
    ('index(a, b ".") == 1 }', "index(a, b) == 1 }", "not_its_own"),
    ("            /^provide:/ {", "            /^provide:/ { next }\n            /^provide:/ {", "not_its_own"),
    (" || gives[path] != package) print", ") print", "provided"),
    ('[ "$package $name $group" = "$HELPER" ] || echo', "true || echo", "helper"),
    ('"${HELPER##* }") [', '"no such") [', "helper"),
    ("""[ "$(stat -c '%U:%G %a' $new)" = """, """true || [ "$(stat -c '%U:%G %a' $new)" = """, "helper_token"),
    ("path !~ /^[A-Z][A-Za-z0-9]*([.][A-Z][A-Za-z0-9]*)+$/ ||", "", "provided"),
    ('[ "$(rpm -qf --qf \'%{NAME}\' "/etc/ivx/vehicle/$name.scope" 2>/dev/null)" != "$package" ] ||', "", "no_plugin"),
    ('tokens "$1" "${2:-}" || return 1', ":", "rights"),
    ('|| rm -f /etc/ivx/vehicle/"$one".token', "|| true", "rights_gone"),
    ('[ -s "$sign" ] || return 0', ":", "no_key"),
    ('[ "${one:-0}" -le "$now" ] || now=$one', ":", "wrong_clock"),
    ("    rm -rf /var/lib/ivx/plugins/.off\n", "", "persons"),
    ('[ -n "$(whose "$AT/$now" "$p")" ] || grep -q -x -F -e "gone $p" "$NEW/bundle" || lacks="$lacks $p"', ":", "alone"),
    ('[ -n "$(whose "$AT/$now" "$p")" ] || grep', "grep", "lacks"),
    ('mv "$ADDED/$p" "$ADDED/.off/$p"', ":", "persons"),
    ("&& put_back &&", "&&", "persons_cut"),
    ('no "not now: the car was not parked"; }', 'say "not now: the car was not parked"; }', "not_parked"),
    ('|| p="$(basename "$d"),-of-no-package"', '|| p=""', "stray"),
    ('[ "$(field "$NEW" theia)" = "$has" ] ||', "true ||", "theia"),
    ('[ "${from#* }" = "$(digest "$AT/$now")" ]', "true", "partial_elsewhere"),
    ('has=$(not_as "$AT/$now" | cut -d\' \' -f1)', "has=", "partial_elsewhere"),
    ('if [ -n "$(field "$3" from)" ] ||', "if false ||", "partial"),
    ('from)" ] || [ -n "${only:-}" ]; then', 'from)" ]; then', "plugin_leaves_the_rest"),
    ('[ -n "${only:-}" ] || { cat; return; }', "cat; return", "plugin_leaves_the_rest"),
    ("    live || echo ivx-system-ui.service\n", "", "plugin_leaves_the_rest"),
    ("    live || echo ivx-system-ui.service\n", "    echo ivx-system-ui.service\n", "plugin_live"),
    ('rc=0; "$LIVE" remove "$only" || rc=$?', "rc=0", "plugin_live"),
    ('    adds "$1" || bad=', "    true || bad=", "plugin_live"),
    ('live && [ -z "$added" ] && [ -n', "live && [ -n", "plugin_live"),
    ('adds "$1" || bad=', 'adds "$1" || true; false && bad=', "plugin_live_refused"),
    ('elif [ "$rc" != 0 ]; then bad=', 'elif false; then bad=', "plugin_live_refused"),
    ('        lets_go "$AT/$ran" || ui_anew=1\n', "", "plugin_live_refused"),
    ('{ live && ui_anew=1 &&', "{ false &&", "plugin_live_refused"),
    ('"$(pids $list $ui)" ]', '"$(pids $list; echo "$was" | tail -n 2)" ]', "plugin_live_refused"),
    ("        3) there= ui_anew=1 ;;", "        3) there= ;;", "plugin_live_keeps"),
    ('if [ "$rc" = 3 ]; then     ', 'if false; then     ', "plugin_live_keeps"),
    ('            come_up ivx-system-ui.service\n', "", "plugin_live_keeps"),
    ("    users \"$1\" || return 1\n", "", "own_user"),
    ('    kept_by "$1" || return 1\n', "", "own_users"),
    ('[ "$of" = "$(its_word "$one")" ] || echo', "true || echo", "own_user"),
    ('elif cut -d: -f1 "$PASSWD" "$GROUP" | grep', "elif false | grep", "own_user"),
    ('ln "$AT/$now/$file" "$AT/.new/$as"', "true", "little_room"),
    ("if (file[p] in new) s", "if (1) s", "little_room"),
    ("(once && !(file[p] in other) ? 0 : kept[file[p]])", "kept[file[p]]", "little_room_back"),
    ('elif [ "$what" = once ]; then [ ! -e "$1/$as" ]', 'elif [ "$what" = once ]; then true; elif false; then [ ! -e "$1/$as" ]', "little_room_back"),
    ('! cmp -s "$1/$as" "$AT/$(in_state former)/$file" ||', "", "spoiled_former"),
    ('[ "$free" -gt "$need" ] ||', "true ||", "little_room"),
    ("|| echo ivx-audiod.service", "|| true", "plugin_leaves_the_rest"),
    ('[ "$said_then" = "$said_now" ] || !', "!", "plugin_leaves_the_rest"),
    ("| grep -q audio || echo", "| grep -q . || echo", "plugin_leaves_the_rest"),
    ('[ -n "${only:-}" ] || systemctl restart ivx-target', "systemctl restart ivx-target", "plugin_leaves_the_rest"),
    ('BEGIN { its["ivx-" only "-system"]; its["ivx-" only "-system-set"] }', "", "system_part"),
    ('else if ($1 == "needs" && $3 in now) its[$2]; next', "; next", "plugin_with_unit"),
    ('{ differ "$1" "$2"; not_as "$1" | cut -d\' \' -f2; }', "true", "partial"),
    ('"$AT/$1" "$AT/$2" "$AT/$2"', '"$AT/$1" "$AT/$2" "$AT/$1"', "partial_bad"),
    ('grep -q -x -F -e "gone $p" "$NEW/bundle" ||', "true ||", "library_goes"),
    ('        rpm --dbpath "$at" -e --test $3 2>&1 || echo "rpm refuses to take out: $3"\n', "", "library_needed"),
    ('        [ -z "$has" ] || no "refused: this car says'.replace("        [ -z", "    [ -z").replace("this car says", "this car's bundle is"), '    true || no "', "beside"),
    ('[ -z "$not" ] || no "refused: built with', 'true || no "refused: built with', "qt"),
    ('[ -z "$not" ] || { echo', "true || { echo", "mixed"),
    ("sha256sum -c --quiet - >/dev/null 2>&1", "cat >/dev/null", "damaged"),
    ('[ -n "$now" ] && whole "$AT/$now"; }', '[ -n "$now" ]; }', "spoiled_way_back"),
    ('! rests "$g" || {', 'true || {', "waits_for_a_path"),
    ('[ -e "$path" ] || exit 0', 'exit 0', "waits_for_a_path"),
    ('exit 1; } || return 1', 'exit 1; } || continue', "waits_for_a_path"),
    ('.needs_path // "/"', '.needs_path // "/dev/ivx-none"', "waits_for_a_path"),
    ('theia-tree reload --check "$g" || : > "$AT/.fails.$g"', 'theia-tree reload --check "$g" || true', "does_not_run"),
    ('[ ! -e "$AT/.fails.$g" ] || {', 'true || {', "does_not_run"),
    ("waiting=$1\n    until=$(($(date +%s) + WAIT))", "waiting=$1\n    until=$((since + WAIT))", "slow"),
    ("|| echo \"starts again and again\"", "|| true", "broken"),
    ("|| { echo failed; return; }", "|| true", "broken"),
    ("- ${c#*=}))", "))", "life_before"),
    ("            enabled*) ;;", "            enabled* | static) ;;", "when_asked"),
    ("            enabled*) ;;", "            enabled*) continue ;;", "does_not_run"),
    ('systemctl try-restart "$u" 2>/dev/null || true; continue', "continue", "when_asked"),
    ("grep -q 'home shown'", "true", "does_not_run"),
    ('[ "$was" = "$(pids $list $ui)" ] ||', "true ||", "does_not_run"),
    ('|| rpm -e --nodeps "$former_only" || return 1', "|| true", "new_plugin_back"),
    ('    logged "$1"\n', "", "log_given"),
    (' && [ "$(wc -l < "$LOGS")" -le 1 ] ||', " ||", "log_none"),
    ("grep -q -x -E ';max=", "grep -q -E ';max=", "log_none"),
    ("&& give_back &&", "&&", "kept"),
    ('write mark "$now $name\\n"', ":", "cut_nina_car_core_2"),
    ('&& rm -f "$AT/mark" && sync', "&& sync", "does_not_run"),
    ('if [ "$(in_state current)" = "$name" ]; then\n        rm', "if false; then\n        rm", "cut_in_commit"),
    ('runs "$AT/$former" || no', 'runs "$AT/$former" || say', "back_fails"),
    ('elif call_on; then waits', 'elif false; then waits', "call_waited_for"),
    ('[ $? = 2 ] && no "not now: a call did not end"; ', "", "call_not_over"),
    ('|| [ "$waits" != "${waited:-}" ]', "", "call_and_driving"),
    ('parked || { [ $? = 2 ] && no "not while a call is on"; ', "parked || { ", "call_market"),
    ('{ groups "$1"; env_changed; }', '{ groups "$1"; }', "env_file"),
    ('    env_was=$(group_env)\n', "", "env_file"),
    ("{ unheard \"the phones' service does not answer\"; return 1; }", "return 0", "call_no_ofono"),
    ('ask_bus() { timeout "$((ASK + 1))" busctl', "ask_bus() { busctl", "call_no_ofono"),
    ("        '' | *[!0-9]*) unheard \"a phone's calls cannot be read\" ;;\n", "", "call_no_ofono"),
    ('    [ -e "$WORK/tmp/begun" ] || exit 0          # refused: nothing was changed\n', '    [ -e "$WORK/tmp/begun" ] || exit 0          # refused: nothing was changed\n    parked || no "not now"\n', "call_not_on_the_way_back"),
    ('    [ -f "$AT/mark" ] || exit 0\n    read -r former name _ < "$AT/mark"\n    if [', '    [ -f "$AT/mark" ] || exit 0\n    parked || no "not now"\n    read -r former name _ < "$AT/mark"\n    if [', "call_not_on_the_way_back"),
    ('    parked || { [ $? = 2 ] && no "not now: a call did not end"; ', '    begin\n    parked || { [ $? = 2 ] && no "not now: a call did not end"; ', "call_cut"),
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
            bad = 0
            for name in sys.argv[1:]:
                wrong, said = run(shop, name)
                bad += bool(wrong)
                print(said, f"{'FAIL' if wrong else 'PASS'} {name} {wrong or ''}", sep="\n", flush=True)
            return bool(bad)
        bad = 0
        with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("IVX_TEST_JOBS", "2"))) as pool:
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
