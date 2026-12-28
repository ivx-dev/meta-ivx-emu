"""ivx-bundle in a guest of one's own: Mender's client, the image's rpm, systemd, Theia and the real packages; a power cut is one.

    python3 guest.py IVX IMAGE.wic.vmdk PACKAGES RUN PORT --theia-state FILE [--newer FOLDER] [CASE... | partials]

IVX: a checkout of ivx (its emulator's library starts the guest). PACKAGES: the .rpm files of the bundle's packages as IMAGE has them.
RUN, PORT: the guest's own folder and ssh port. The other bundles are made of the same packages (repack.py): new releases that ask for
each other's exact build, one with a process that dies, one without a plugin.
Until an image has them, the module, its unit, theia-state and the image's own bundle are laid into the guest here. A plugin of the
image that is not among PACKAGES is taken out of the guest first. An image without the key of its tokens gets one in the guest.
--newer: .rpm files of later builds that name a right more, for the case `rights` (Cabin's rear windows). The guest asks no server for updates and has no key of Nina's.
Needs docker with the image that has mender-artifact (TOOL), rpmbuild, qemu.
"""
import argparse
import concurrent.futures
import http.server
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import repack  # noqa: E402

FILES = HERE.parents[1] / "recipes-mender/ivx-update-modules/files"
TOOL = "mendersoftware/create-artifact-worker:v4.1.5"
AT = "/var/lib/ivx/bundles"
REAR = "Vehicle.Cabin.Door.Row2.DriverSide.Window."
KEY = """cd /etc/kuksa-val; [ ! -s jwt.key ] || exit 0; umask 077
openssl genrsa -out jwt.key 3072 2>/dev/null && openssl rsa -in jwt.key -pubout 2>/dev/null > /tmp/pub && cat /tmp/pub > jwt.key.pub || exit 1
for t in /etc/ivx/vehicle/*.token; do
    b=$(cut -d. -f1,2 $t); s=$(printf %s "$b" | openssl dgst -sha256 -sign jwt.key | openssl base64 -A | tr '+/' '-_' | tr -d =); printf %s "$b.$s" > $t
done; sync; echo made"""
DIES = b"#!/bin/sh\necho planted: this plugin dies\nexit 1\n"


class Bundles:
    def __init__(self, packages, out):
        self.out, self.made = out, {}
        self.old = {repack.ask(p, "%{NAME}"): p for p in packages.glob("*.rpm")}
        self.theia = self.qt = None

    def evr(self, name, release):
        return f"{repack.ask(self.old[name], '%{VERSION}')}-{release}"

    def make(self, name, release=None, without=(), replace=None):
        """release None: the packages as they are."""
        d = self.out / name
        d.mkdir(parents=True)
        parts = {n: p for n, p in self.old.items() if n not in without}
        if release:
            exact = {n: self.evr(n, release) for n in self.old}
            with concurrent.futures.ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda n: repack.make(parts[n], d, release, exact, (replace or {}).get(n, {})), parts))
        else:
            for p in parts.values():
                shutil.copy(p, d)
        subprocess.run([str(FILES / "ivx-bundle-list"), name, self.theia, self.qt, str(d)], check=True, stderr=subprocess.DEVNULL)
        self.made[name] = {n: self.evr(n, release) if release else repack.ask(p, "%{VERSION}-%{RELEASE}") for n, p in parts.items()}

    def partial(self, name, start, release, package, replace=None):
        """The bundle `start` with another build of one package: only that one is in it. What it is as a whole is kept for the next."""
        whole, d = self.out / f"{name}-whole", self.out / name
        begun = self.out / f"{start}-whole"
        begun = begun if begun.exists() else self.out / start
        shutil.copytree(begun, whole)
        (whole / "bundle").unlink()
        next(p for p in whole.glob("*.rpm") if repack.ask(p, "%{NAME}") == package).unlink()
        repack.make(self.old[package], whole, release, {}, replace or {})
        shutil.copytree(whole, d)
        for folder, more in ((whole, []), (d, [str(begun)])):
            subprocess.run([str(FILES / "ivx-bundle-list"), name, self.theia, self.qt, str(folder), *more], check=True, stderr=subprocess.DEVNULL)
        self.made[name] = self.made[start] | {package: self.evr(package, release)}

    def artifact(self, name, device):
        d = self.out / name
        args = ["write", "module-image", "-T", "ivx-bundle", "-n", name, "-t", device, "-o", f"/out/{name}.mender"]
        for f in sorted(d.iterdir()):
            args += ["-f", f"/out/{name}/{f.name}"]
        subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}", "-v", f"{self.out}:/out", "--entrypoint",
                        "mender-artifact", TOOL, *args], check=True, capture_output=True)
        if sign := os.environ.get("IVX_SIGN_BUNDLE"):                # a unit with the security zone takes none that the fleet has not signed
            subprocess.run([sign, str(self.out / f"{name}.mender")], check=True, capture_output=True)
        return self.out / f"{name}.mender"


class Guest:
    def __init__(self, ivx, image, run, port):
        sys.path.insert(0, str(ivx / "integration/emu"))
        from ivxemu import pki, vm
        self.pki, self.run, self.port = pki, run, port
        run.mkdir(parents=True, exist_ok=True)
        mask = "".join(f" systemd.mask={u}" for u in ("mender-authd.service", "mender-updated.service"))
        cfg = vm.VmConfig(image=str(image), kernel=str(image.parent / "bzImage-qemux86-64.bin"), run_dir=str(run), ssh_port=port, forwards={}, dial_ports={},
                          flexgw_path=str(run / "gw.sock"), display="none", gpu="virtio-vga", audio="silent", name=f"ivx-bundle-{port}")
        cfg.append += mask
        self.vm = vm.Vm(cfg, lambda *event: None)

    def ssh(self, command, timeout=300, data=None):
        r = subprocess.run(["ssh", "-q", "-p", str(self.port), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "BatchMode=yes",
                            "-o", "ConnectTimeout=5", "root@127.0.0.1", command], input=data, capture_output=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    def must(self, command, **k):
        code, out = self.ssh(command, **k)
        assert code == 0, f"{command[:120]}: {code}: {out[-800:]}"
        return out.strip()

    def put(self, local, to, mode="644"):
        self.must(f"mkdir -p $(dirname {to}) && cat > {to} && chmod {mode} {to}", data=pathlib.Path(local).read_bytes())

    def wait(self, what, command, seconds=90):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            try:
                if self.ssh(command, timeout=20)[0] == 0:
                    return
            except subprocess.TimeoutExpired:
                pass
            time.sleep(0.5)
        raise AssertionError(f"not within {seconds} s: {what}")

    def on(self, fresh=False):
        self.vm.start(fresh=fresh)
        self.wait("ssh", "true")

    def cut(self):
        """The power goes: what the guest had not written yet is lost."""
        os.killpg(self.vm.proc.pid, signal.SIGKILL)
        self.vm.proc.wait()

    # What ivxemu.pki needs of a guest
    def exec(self, command, check=False):
        r = self.ssh(command)
        assert not check or r[0] == 0, r[1]
        return type("R", (), {"returncode": r[0], "stdout": r[1], "stderr": r[1]})

    def put_file(self, path, data, mode="644"):
        self.must(f"cat > {path} && chmod {mode} {path}", data=data)


class Server:
    """What Mender's client asks of its server, played: one deployment at a time, and what the car says of it."""

    def __init__(self, folder, device):
        self.folder, self.device, self.offer, self.asked, self.said = folder, device, None, 0, []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self, code, body=b""):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def any(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if self.path.endswith("/auth_requests"):
                    return self.answer(200, b"a-played-token")
                if "/deployments/next" in self.path:
                    outer.asked += 1
                    if not outer.offer:
                        return self.answer(204)
                    return self.answer(200, json.dumps({"id": outer.offer + "-1", "artifact": {
                        "artifact_name": outer.offer, "device_types_compatible": [outer.device],
                        "source": {"uri": f"http://10.0.2.2:{outer.port}/{outer.offer}.mender", "expire": "2030-01-01T00:00:00Z"}}}).encode())
                if self.path.endswith("/status"):
                    outer.said.append(json.loads(body)["status"])
                    if outer.said[-1] in ("success", "failure", "already-installed"):
                        outer.offer = None
                    return self.answer(204)
                if self.path.endswith("/log"):          # any other answer than 204, and the client says it all again a minute later
                    return self.answer(204)
                if self.path.endswith(".mender"):
                    return self.answer(200, (outer.folder / self.path.lstrip("/")).read_bytes())
                self.answer(200)
            do_GET = do_POST = do_PUT = do_PATCH = any

            def log_message(self, *a):
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def wait(self, status, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if status in self.said:
                return
            time.sleep(0.5)
        raise AssertionError(f"the car did not say {status} within {seconds} s: {self.said}, asked {self.asked} times")


class Proof:
    def __init__(self, guest, bundles, newer=None):
        self.g, self.b, self.now, self.newer = guest, bundles, "image", newer

    def prepare(self, theia_state):
        g, b = self.g, self.b
        g.on(fresh=True)
        g.must("rm -f /var/lib/nina/.config/fsttm/gemini.key; PATH=$PATH:/opt/theia/bin theia-tree restart nina_core")
        g.pki.provision(g, pki_dir=g.run / "pki")
        if g.must(KEY) == "made":
            print("      the image has no key of its tokens: one was made in the guest, and the tokens signed anew")
            g.cut()
            g.on()
        b.theia, b.qt = g.must("rpm -q --qf '%{VERSION}' theia-runtime"), g.must("rpm -q --qf '%{VERSION}' qtbase")
        b.make("image")
        b.make("good", "r1")
        b.make("dies", "r2", replace={"ivx-plugin-feeds": {"/usr/libexec/ivx/feeds/feeds": DIES}})
        b.make("less", "r3", without=["ivx-plugin-videos"])
        b.make("next", "r4")
        air = next(p for p in ("ivx-hvac-system-set", "ivx-plugin-climate-set", "ivx-plugin-hvac") if p in b.old)
        self.air = "ivx-hvac-set" if air == "ivx-plugin-hvac" else "ivx-climate-set"
        b.make("wider", "r5", replace={air: {f"/etc/ivx/vehicle/{self.air}.scope": b"group:ivx-hvac\nactuate:Vehicle.Body.Trunk.Rear.IsOpen\n"}})
        names = ["good", "dies", "less", "next", "wider"]
        feeds = "ivx-plugin-feeds"
        b.partial("p1", "image", "r6", feeds)
        b.partial("p2", "p1", "r7", feeds)
        b.partial("p2dies", "p1", "r8", feeds, {"/usr/libexec/ivx/feeds/feeds": DIES})
        names += ["p1", "p2", "p2dies"]
        if self.newer:
            old, b.old = b.old, b.old | {repack.ask(p, "%{NAME}"): p for p in self.newer.glob("*.rpm")}
            assert set(b.old) == set(old), "--newer has a package that the image has not"
            b.make("newer")
            b.old = old
            names.append("newer")
        others = g.must("for d in /usr/share/ivx/plugins/*/; do rpm -qf --qf '%{NAME}\\n' ${d%/}; done | sort -u").split()
        others = [p for p in others if p not in b.old]
        if others:
            g.must("rpm -e --nodeps " + " ".join(others))
            print(f"      taken out of the guest: {len(others)} plugins of the image that are not among the packages")
        # Images up to December 2026: theia-rig asks for every plugin, so none could go. Now it only recommends them.
        if "ivx-plugin-" in g.must("rpm -q --requires theia-rig"):
            g.must("rpm -e --justdb --nodeps theia-rig")
            print("      this image's theia-rig asks for every plugin: taken out of rpm's list in the guest")
        has = self.has()
        assert has == b.made["image"], f"the packages are not the image's: {has}"
        g.put(FILES / "ivx-bundle", "/usr/share/mender/modules/v3/ivx-bundle", "755")
        g.put(FILES / "ivx-bundle-resume.service", "/usr/lib/systemd/system/ivx-bundle-resume.service")
        g.put(theia_state, "/opt/theia/bin/theia-state", "755")
        g.must(f"mkdir -p {AT}/image && systemctl daemon-reload && systemctl enable ivx-bundle-resume")
        tar = subprocess.run(["tar", "-C", str(b.out / "image"), "-c", "."], capture_output=True, check=True).stdout
        g.must(f"tar -x -C {AT}/image && printf 'current image\\nformer -\\n' > {AT}/state && sync", data=tar)
        device = g.must("cat /var/lib/mender/device_type /etc/mender/device_type /data/mender/device_type 2>/dev/null | sed -n 's/^device_type=//p' | head -1")
        g.put(FILES / "vehicle-domains", "/usr/share/ivx/vehicle-domains")
        for name in names:
            g.put(b.artifact(name, device), f"/var/lib/bundle-test/{name}.mender")
        self.car("parked")
        self.server = Server(b.out, device)

    def car(self, state):
        self.g.must(f"sed -i 's/^car .*/car {state}/' /etc/ivx/vehicle-standin")
        self.g.wait(f"State Management says {state}", f"[ \"$(/opt/theia/bin/theia-state)\" = {state.upper()} ]", 30)

    def has(self):
        out = self.g.must("rpm -q --qf '%{NAME} %{VERSION}-%{RELEASE}\\n' " + " ".join(sorted(self.b.old)) + " | grep -v 'is not installed'; true")
        return dict(line.split() for line in out.splitlines())

    def mender(self, name):
        """mender-update install, as a person or the server's order does: the last lines and its exit code."""
        t = time.monotonic()
        code, out = self.g.ssh(f"mender-update install /var/lib/bundle-test/{name}.mender 2>&1", timeout=400)
        print(f"      mender-update install {name}: {code}, {time.monotonic() - t:.0f} s")
        return code, out

    def is_whole(self, name):
        """The guest has bundle `name` and no other, on the disk as rpm knows it, and all of it runs."""
        has = self.has()
        assert has == self.b.made[name], f"not {name}: " + str({k: v for k, v in has.items() if self.b.made[name].get(k) != v})
        # An image has made its tokens of the .scope files and has them no more.
        wrong = self.g.ssh("rpm -V --nomtime --noconfig " + " ".join(sorted(has)) + " | grep -v '^missing .*/etc/ivx/vehicle/[^/]*[.]scope$'")[1].strip()
        assert not wrong, f"the disk is not what rpm says: {wrong[:600]}"
        self.g.wait("Home", "journalctl -b -u ivx-system-ui -o cat --no-pager | grep -q 'home shown' && systemctl is-active -q ivx-system-ui ivx-audiod && pgrep -f '^/usr/bin/nina-car-core( |$)'")
        pids = self.g.must("(systemctl show -p MainPID ivx-system-ui ivx-audiod; pgrep -f '^/usr/bin/nina-car-core( |$)') | sort")
        for f in self.g.must("ls /usr/lib/theia/tree.d | grep '^ivx-'").split():
            if any(f"/usr/lib/theia/tree.d/{f}" in repack.ask(self.b.old[p], "[%{FILENAMES}\\n]").splitlines() for p in has):
                self.g.must(f"PATH=$PATH:/opt/theia/bin; theia-tree list | grep -q -w {f.removesuffix('.json')}")
        time.sleep(6)
        assert pids == self.g.must("(systemctl show -p MainPID ivx-system-ui ivx-audiod; pgrep -f '^/usr/bin/nina-car-core( |$)') | sort"), "a unit started again"

    def state(self):
        return self.g.must(f"cat {AT}/state; ls {AT}/mark 2>/dev/null; true").split()

    def times(self):
        """When rpm laid each package."""
        return dict(line.split() for line in self.g.must("rpm -q --qf '%{NAME} %{INSTALLTIME}.%{INSTALLTID}\\n' " + " ".join(sorted(self.has()))).splitlines())

    # ---- the cases, one after the other in one guest

    def partial(self):
        """of 24 packages one is brought and laid; one that starts from another bundle is refused"""
        before = self.times()
        code, out = self.mender("p2")
        assert code and "it starts from p1, this car has image" in out and self.times() == before, (code, out[-1500:])
        code, out = self.mender("p1")
        assert code == 0 and "1 of its " in out, (code, out[-1500:])
        print("      " + "\n      ".join(x[x.index("ivx-bundle:"):] for x in out.splitlines() if "it took" in x or "were laid" in x))
        self.g.must("mender-update commit")
        now = self.times()
        assert {k for k in now if now[k] != before[k]} == {"ivx-plugin-feeds"}, "others were laid too"
        self.is_whole("p1")
        self.now = "p1"

    def partial_dies(self):
        """its one plugin dies: Mender takes it back, and no other package is laid"""
        before = self.times()
        code, out = self.mender("p2dies")
        assert "does not run: ivx-feeds" in out and "p1 runs again" in out, (code, out[-1500:])
        now = self.times()
        assert {k for k in now if now[k] != before[k]} == {"ivx-plugin-feeds"}, "others were laid too"
        self.is_whole("p1")

    def partial_cut(self):
        """the power goes when it was laid and is looked at; then it goes in"""
        self.cut(f"[ -f {AT}/mark ] && rpm -q ivx-plugin-feeds | grep -q r7 && ! pgrep -x rpm", 1, "p2", "r7")
        code, out = self.mender("p2")
        assert code == 0 and "p2 runs" in out, (code, out[-1500:])
        self.g.must("mender-update commit")
        self.is_whole("p2")
        self.now = "p2"

    def good(self):
        """a good bundle goes in, all of it runs, and the shell alone cannot go in after it"""
        starts = "journalctl -b -o cat --no-pager _PID=1 | grep -c -e '^Started IVX System UI' -e '^Started Nina.s core'"
        before = int(self.g.must(starts))
        code, out = self.mender("good")
        assert code == 0 and "good runs" in out, out[-1500:]
        assert int(self.g.must(starts)) == before + 2, "the shell or her core was started more than once"
        self.is_whole("good")
        self.g.must("mender-update commit")
        assert self.state() == ["current", "good", "former", "image"], self.state()
        code, out = self.g.ssh(f"cd {AT}/image && rpm -U --test --oldpackage ivx-system-ui.rpm")
        assert code and "is needed by (installed) ivx-plugin-" in out, out
        self.now = "good"

    def dies(self):
        """a plugin that dies: Mender takes it back by itself, and the former one runs"""
        code, out = self.mender("dies")
        assert "does not run: ivx-feeds" in out and f"{self.now} runs again" in out, (code, out[-1500:])
        self.is_whole(self.now)
        assert self.state()[:2] == ["current", self.now] and len(self.state()) == 4, self.state()

    def wider(self):
        """a plugin that would set what is another's (the climate, the trunk): refused before anything is touched"""
        code, out = self.mender("wider")
        assert code and f"{self.air}: actuate:Vehicle.Body.Trunk" in out and len(self.state()) == 4, (code, out[-1500:])
        self.is_whole(self.now)

    def asks(self, token, what, *args):
        """What the Databroker says to a program with this token."""
        return self.g.ssh(f"timeout 4 {self.sim} --token /etc/ivx/vehicle/{token}.token --{what} {' '.join(args)} 2>&1 | head -c 400")[1].strip()

    def rights(self):
        """a later build of a plugin names a right more: with its bundle it has it, on the way back it has not"""
        assert self.newer, "needs --newer"
        self.sim = self.g.must("command -v ivx-flexgw-sim || rpm -ql ivx-flexgw-sim | grep -m1 'bin/\\|libexec/'")

        def may():
            seen, moved = self.asks("ivx-cabin", "watch", REAR + "Position"), self.asks("ivx-cabin-set", "request", "v2", REAR + "Position", "30")
            print(f"      with {self.has()['ivx-plugin-cabin-management'][-20:]}: reads: {seen[-110:]!r}; sets: {moved[-110:]!r}")
            return REAR in seen and "denied" not in seen.lower(), moved.endswith("\nok")
        front = self.asks("ivx-cabin", "watch", REAR.replace("Row2", "Row1") + "Position")
        assert "Row1" in front and "denied" not in front.lower(), "the front window cannot be read either: " + front
        assert may() == (False, False), "the older one has the right already"
        for commit in (False, True):
            code, out = self.mender("newer")
            assert code == 0 and "newer runs" in out, out[-1500:]
            assert may() == (True, True)
            self.is_whole("newer")
            if not commit:
                code, out = self.g.ssh("mender-update rollback 2>&1")
                assert code == 0 and f"{self.now} runs again" in out, (code, out[-1500:])
                assert may() == (False, False), "the way back left the right"
                self.is_whole(self.now)
        self.g.must("mender-update commit")
        self.now = "newer"
        logs = self.g.must("ls -l /etc/ivx/vehicle | sed 1d | awk '{print $1, $3, $4, $NF}'; stat -c '%a %U %n' /etc/kuksa-val/jwt.key")
        print("      " + logs.replace("\n", "\n      "))
        assert ".scope" not in logs, logs

    def waits(self):
        """ready: nothing begins; parked: it does. The plugin that this one lacks is gone"""
        self.car("ready")
        self.g.must("systemd-run -q --unit e-install -p StandardOutput=file:/var/lib/bundle-test/said -p StandardError=inherit mender-update install /var/lib/bundle-test/less.mender")
        time.sleep(15)
        assert self.has() == self.b.made[self.now] and len(self.state()) == 4, "it began while the car was not parked"
        self.g.must("systemctl is-active e-install || { cat /var/lib/bundle-test/said; exit 1; }")
        self.car("parked")
        self.g.wait("installed", "grep -q 'less runs' /var/lib/bundle-test/said", 200)
        self.g.wait("Mender is done", "! systemctl is-active -q e-install", 60)
        self.g.must("mender-update commit")
        self.is_whole("less")
        assert "ivx-videos" not in self.g.must("PATH=$PATH:/opt/theia/bin; theia-tree list")
        self.now = "less"

    def cut(self, when, seconds=0.0, name="next", release="r4"):
        self.g.must("rm -f /var/lib/bundle-test/said; systemctl reset-failed e-cut 2>/dev/null; "
                    "systemd-run -q --unit e-cut -p StandardOutput=file:/var/lib/bundle-test/said -p StandardError=inherit "
                    f"mender-update install /var/lib/bundle-test/{name}.mender")
        self.g.must(f"for i in $(seq 3000); do {{ {when}; }} && exit 0; sleep 0.02; done; exit 1", timeout=200)     # watched in the guest: it is short
        time.sleep(seconds)
        half = self.g.ssh(f"rpm -qa --qf '%{{NAME}} %{{RELEASE}}\\n' 2>/dev/null | grep -c ' {release}$'")[1].strip()
        self.g.cut()
        self.g.on()
        self.g.wait("the car is up", "systemctl is-system-running | grep -q -e running -e degraded", 90)
        print(f"      cut with {half} new packages in rpm's list; after the start: " + self.g.must("journalctl -b -u ivx-bundle-resume -o cat --no-pager | grep ivx-bundle: ; true"))
        assert "mark" not in " ".join(self.state()), self.state()
        self.is_whole(self.now)
        code, out = self.g.ssh("mender-update rollback 2>&1")      # what Mender itself has of it, ended as it wants
        print(f"      mender-update rollback: {code} {out.strip().splitlines()[-1:]}")
        self.is_whole(self.now)

    def cut_begun(self):
        """the power goes when rpm begins"""
        self.cut(f"[ -f {AT}/mark ]")

    def cut_middle(self):
        """the power goes in the middle of rpm's transaction"""
        self.cut("n=$(rpm -qa --qf '%{RELEASE}\\n' 2>/dev/null | grep -c '^r4$'); [ $n -ge 4 ] && [ $n -le 11 ]")

    def cut_after(self):
        """the power goes while the new one is looked at"""
        self.cut("[ $(rpm -qa --qf '%{RELEASE}\\n' | grep -c '^r4$') -ge 15 ] && ! pgrep -x rpm", 3)

    def client(self, script):
        """Mender's client runs from the next start on, with the played server."""
        conf = {"ServerURL": f"http://10.0.2.2:{self.server.port}", "TenantToken": "x", "UpdatePollIntervalSeconds": 5, "RetryPollIntervalSeconds": 5,
                "InventoryPollIntervalSeconds": 60, "StateScriptRetryIntervalSeconds": 5}
        self.g.must("cat > /etc/mender/mender.conf", data=json.dumps(conf).encode())
        self.g.must("rm -rf /etc/mender/scripts")
        if script:
            self.g.put(FILES / "Sync_Enter_10_parked", "/etc/mender/scripts/Sync_Enter_10_parked", "755")
            self.g.must("printf 3 > /etc/mender/scripts/version")
        self.g.vm.cfg.append = " ".join(w for w in self.g.vm.cfg.append.split() if not w.startswith("systemd.mask=mender-"))
        self.g.must("sync")
        self.g.cut()
        self.g.on()
        self.g.wait("the car is up", "systemctl is-system-running | grep -q -e running -e degraded", 90)

    def server_off(self):
        """from the server, without the script: the car is switched off while the update waits for it to be parked"""
        s = self.server
        self.car("ready")
        self.client(script=False)
        self.car("ready")
        s.said, s.offer = [], "good"
        s.wait("installing", 90)
        time.sleep(5)
        self.g.cut()
        self.g.on()
        try:
            s.wait("failure", 120)
        finally:
            print(f"      the car said: {s.said}")
        self.is_whole(self.now)

    def server_script(self):
        """from the server, with the script: a car that is not parked does not ask; parked it installs and says success"""
        s = self.server
        self.client(script=True)
        self.car("ready")
        time.sleep(8)
        s.said, s.offer, before = [], "good", s.asked
        time.sleep(20)
        assert s.asked == before and s.said == [], f"it asked: {s.asked - before} times, {s.said}"
        self.g.cut()
        self.g.on()
        self.car("parked")
        try:
            s.wait("success", 200)
        except AssertionError:
            print(self.g.ssh("journalctl -b -u mender-updated -o cat --no-pager | sed 's/^record_id=[0-9]* //; s/time=[^ ]* [^ ]* //' | tail -25")[1])
            raise
        finally:
            print(f"      the car said: {s.said}")
        self.is_whole("good")
        self.now = "good"

    def after(self):
        """and the next one goes in; the plugin that was gone is there again"""
        code, out = self.mender("next")
        assert code == 0 and "next runs" in out, out[-1500:]
        self.g.must("mender-update commit")
        self.is_whole("next")
        self.now = "next"


CASES = ["good", "rights", "dies", "wider", "waits", "cut_begun", "cut_middle", "cut_after", "after", "server_off", "server_script"]
PARTIAL = ["partial", "partial_dies", "partial_cut"]      # in a guest of their own, for they start from the image's bundle


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ivx", type=pathlib.Path)
    p.add_argument("image", type=pathlib.Path)
    p.add_argument("packages", type=pathlib.Path)
    p.add_argument("run", type=pathlib.Path)
    p.add_argument("port", type=int)
    p.add_argument("--theia-state", required=True)
    p.add_argument("--newer", type=pathlib.Path)
    p.add_argument("--keep", action="store_true", help="the guest stays for a look")
    p.add_argument("cases", nargs="*", default=CASES)
    a = p.parse_intermixed_args()
    assert a.port != 2272, "that is the owner's guest"
    bad = 0
    with tempfile.TemporaryDirectory(dir=a.run.parent) as t:
        g = Guest(a.ivx, a.image, a.run, a.port)
        proof = Proof(g, Bundles(a.packages, pathlib.Path(t)), a.newer)
        try:
            begin = time.monotonic()
            proof.prepare(a.theia_state)
            print(f"ready after {time.monotonic() - begin:.0f} s", flush=True)
            for c in PARTIAL if a.cases == ["partials"] else a.cases or [c for c in CASES if a.newer or c != "rights"]:
                try:
                    getattr(proof, c)()
                    print("PASS", c, "-", getattr(proof, c).__doc__, flush=True)
                except (AssertionError, subprocess.TimeoutExpired) as e:
                    bad += 1
                    print("FAIL", c, "-", getattr(proof, c).__doc__, "\n     ", str(e)[:1800], flush=True)
                    break
        finally:
            if not a.keep:
                g.vm.stop()
                (a.run / "disk.qcow2").unlink(missing_ok=True)
    return bad


if __name__ == "__main__":
    sys.exit(main())
