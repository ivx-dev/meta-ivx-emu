"""The update that a person starts (ivx-docs, IVX-PLT-UPD), on the build machine: the helper and Mender's state scripts themselves, against a
played update server (TLS, in a network of its own) with Mender's client, its D-Bus service and systemd played.

    python3 host.py            every case; then each rule taken away in turn, and its case must fail
    python3 host.py CASE       one, with what was said

Needs bwrap, curl, jq and openssl. What ivx-bundle says of an update: tests/ivx-update-modules.
"""
import atexit
import concurrent.futures
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
FILES = HERE.parents[1] / "recipes-mender/ivx-update-modules/files"
SCRIPTS = ("Sync_Enter_05_ivx_consent", "Sync_Enter_10_parked", "Download_Leave_50_ivx_same", "Download_Error_50_ivx_failed", "Idle_Enter_50_ivx_over")
TEXTS = {n: (FILES / n).read_text() for n in ("ivx-update-ask", "ivx-update-station", "ivx-update-step", "ivx-update-first.timer", "ivx-update-first.service", *SCRIPTS)}
PROXY = "http://127.0.0.1:41001"        # what the real mender-auth gives for its server: its own proxy (another port with each token)
ADDRESS, TOKEN, LINK = "192.0.2.1", "eyJ.first-token.sig", "https://192.0.2.1/link/artifact?signature=SECRET"

# What the car has beside ours. /play holds how each does.
PLAYED = {
    "busctl": r"""#!/bin/sh
for w in "$@"; do :; done
echo "$w" >> /play/bus
[ "$w" != FetchJwtToken ] || [ ! -e /play/slow-bus ] || /usr/bin/sleep 9
[ ! -e /play/no-authd ] || exit 1
case "$w" in
GetJwtToken) printf '{"type":"ss","data":["%s","%s"]}\n' "$(cat /play/token)" "$(cat /play/server)" ;;
FetchJwtToken) for f in token server; do [ ! -e /play/$f.next ] || mv /play/$f.next /play/$f; done; echo '{"type":"b","data":[true]}' ;;
esac
""",
    "mender-update": r"""#!/bin/sh
echo "$*" >> /play/client
case "$1" in
show-provides) printf 'artifact_name=%s\nrootfs-image.ivx-bundle.version=a "b" = c\\d\n' "$(cat /play/name)" ;;
show-artifact) cat /play/runs ;;
check-update) [ ! -e /play/no-client ] ;;
esac
""",
    "systemctl": '#!/bin/sh\necho "$*" >> /play/systemctl\n',
    "theia-state": '#!/bin/sh\n[ "$(cat /play/car)" = "$2" ]\n',
    "sleep": "#!/bin/sh\nexec /usr/bin/sleep 0.02\n",
    "curl": '#!/bin/sh\necho "$*" >> /play/arguments\nexec /usr/bin/curl "$@"\n',
    "jq": '#!/bin/sh\necho "$*" >> /play/arguments\nexec /usr/bin/jq "$@"\n',
    # Files of another user cannot be made in here: those that /play/theias names are said to be theia's.
    "stat": '#!/bin/sh\nfor f in "$@"; do :; done\nif grep -q -x "$f" /play/theias 2>/dev/null; then echo 910; else exec /usr/bin/stat "$@"; fi\n',
}
SERVER = r"""
import http.server, json, pathlib, ssl, threading, time
P = pathlib.Path("/play")
class H(http.server.BaseHTTPRequestHandler):
    def do(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        with open(P / "requests", "a") as f:
            f.write(json.dumps([self.command, self.path, self.headers.get("Authorization"), json.loads(body or "null")]) + "\n")
        (P / "port").write_text(str(self.server.server_port))
        good = self.headers.get("Authorization") == "Bearer " + (P / "takes").read_text().strip()
        code, answer = (int((P / "code").read_text()), (P / "answer").read_text()) if good else (401, "{}")
        if good and self.path.startswith("/api/devices/v2/") and (P / "older").exists(): code, answer = 404, "404 page not found"
        if (P / "slow").exists(): time.sleep(float((P / "slow").read_text()))
        self.send_response(code)
        if code in (301, 302): self.send_header("Location", (P / "link").read_text().strip())
        if code != 204: self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        if code != 204: self.wfile.write(answer.encode())
    do_GET = do_POST = do_PUT = do
    def log_message(self, *a): pass
for port in (80, 41001, 41002):         # 80: who asks without a port is heard too
    threading.Thread(target=http.server.HTTPServer(("127.0.0.1", port), H).serve_forever, daemon=True).start()
s = http.server.HTTPServer(("192.0.2.1", 443), H)
c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain("/play/cert", "/play/key")
s.socket = c.wrap_socket(s.socket, server_side=True)
(P / "up").touch()
s.serve_forever()
"""


# /usr/bin of the car: this machine's programs, and the System UI while /play/ui is there.
USR_BIN = pathlib.Path(tempfile.mkdtemp(prefix="ivx-update-"))
atexit.register(shutil.rmtree, USR_BIN)
for one in os.listdir("/usr/bin"):
    (USR_BIN / one).symlink_to("/host/" + one)
(USR_BIN / "ivx-system-ui").symlink_to("/play/ui")


class Car:
    def __init__(self, at, texts):
        self.at, self.said, self.texts = at, "", texts
        for d in ("etc-mender/scripts", "bin", "play", "run/ivx-update", "run/ivx-update-own", "scripts", "libexec", "mender/modules/v3/payloads/0000/tree/header", "inventory", "var/lib/mender"):
            (at / d).mkdir(parents=True)
        for folder, some in (("bin", PLAYED), ("scripts", {n: texts[n] for n in SCRIPTS}), ("libexec", {"ask": texts["ivx-update-ask"], "station": texts["ivx-update-station"], "step": texts["ivx-update-step"]}),
                             ("inventory", {"mender-inventory-a": "#!/bin/sh\necho mac=1\necho mac=2\necho os=IVX 1 = x\n", "mender-inventory-v": "#!/bin/sh\necho mender_client_version=5.2.1\n"})):
            for n, text in some.items():
                (at / folder / n).write_text(text)
                (at / folder / n).chmod(0o755)
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", at / "play/key", "-out", at / "play/cert", "-days", "2",
                        "-subj", "/CN=played", "-addext", "subjectAltName=IP:" + ADDRESS], check=True, capture_output=True)
        (at / "mender/device_type").write_text("device_type=ivx-emu\n")
        self.play(token=TOKEN, takes=TOKEN, server=PROXY, name="car-1", runs="car-1", car="PARKED", server_py=SERVER)
        self.offers("car-2")
        self.ui(True)

    def ui(self, there):
        f = self.at / "play/ui"
        f.write_text("") if there else f.unlink()
        if there:
            f.chmod(0o755)

    def play(self, **files):
        for n, text in files.items():
            (self.at / "play" / n.replace("_", ".")).write_text(text + "\n")

    def offers(self, name):
        self.play(code="200" if name else "204", answer=json.dumps({"id": "d1", "artifact": {"artifact_name": name, "source": {"uri": LINK, "expire": "x"}, "device_types_compatible": ["ivx-emu"]}}))

    def sh(self, command, server=True):
        a = self.at
        start = f"ip link set lo up; ip addr add {ADDRESS}/32 dev lo; rm -f /play/up; python3 -I /play/server.py & n=0; until [ -e /play/up ] || [ $n -gt 400 ]; do /usr/bin/sleep 0.02; n=$((n+1)); done; " if server else ""
        r = subprocess.run(["bwrap", "--unshare-all", "--die-with-parent", "--uid", "0", "--gid", "0", "--cap-add", "ALL", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--bind", f"{a}/var", "/var", *(w for d in ("sbin", "lib", "lib64") for w in ("--ro-bind", f"/usr/{d}", f"/usr/{d}")), "--ro-bind", "/usr/bin", "/host", "--ro-bind", USR_BIN, "/usr/bin", "--ro-bind", "/etc/alternatives", "/etc/alternatives",
                            "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/sbin", "/sbin", "--bind", f"{a}/inventory", "/usr/share/mender/inventory",
                            "--bind", f"{a}/libexec", "/usr/libexec/ivx-update", "--bind", f"{a}/run", "/run", "--bind", f"{a}/play", "/play", "--bind", f"{a}/mender", "/var/lib/mender", "--bind", f"{a}/etc-mender", "/etc/mender", "--bind", f"{a}/scripts", "/etc/mender/scripts",
                            "--ro-bind", f"{a}/bin", "/car", "--clearenv", "--setenv", "PATH", "/car:/usr/bin:/usr/sbin:/sbin", "--setenv", "CURL_CA_BUNDLE", "/play/cert", "--setenv", "HOME", "/tmp",
                            "sh", "-c", f"{start}{command}; rc=$?; kill %1 2>/dev/null; exit $rc"], capture_output=True, text=True, timeout=60)
        self.said += f"$ {command}\n{r.stdout}{r.stderr}-> {r.returncode}\n"
        return r

    def ask(self, word, server=True):
        """UCM asks: what `state` says then. The path unit starts the helper."""
        (self.at / "run/ivx-update/ask").write_text(word + "\n")
        assert self.sh("/usr/libexec/ivx-update/ask", server).returncode == 0
        assert not (self.at / "run/ivx-update/ask").exists(), "asked again and again"
        return self.step()

    def state(self):
        f = self.at / "run/ivx-update/state"
        return json.loads(f.read_text()) if f.exists() else {"step": None, "reason": None}

    def step(self):
        return self.state()["step"]

    def file(self, name):
        f = self.at / "run/ivx-update" / name
        return f.read_text() if f.exists() else None

    def scripts(self, state):
        """As Mender runs them (artifact/v3/scripts/executor.cpp): by name, up to the first that is not good, but all of *_Error. 0: go on."""
        for one in sorted(n for n in SCRIPTS if n.startswith(state + "_")):
            code = self.sh("/etc/mender/scripts/" + one, False).returncode
            if code and "_Error" not in state:
                return code
        return 0

    def client(self, gives=None):
        """One round of the client's daemon after its poll was due (state_machine.cpp). gives: the artifact's name; None: nothing there. What it came to."""
        if code := self.scripts("Sync_Enter"):
            if code != 21:
                self.scripts("Idle_Enter")
            return "held" if code == 21 else "did not ask"
        out = "nothing"
        if gives:
            (self.at / "mender/modules/v3/payloads/0000/tree/header/artifact_name").write_text(gives)
            out = "refused" if self.scripts("Download_Leave") else "installs"
            if out == "refused":
                self.scripts("Download_Error")
        if out != "installs":
            self.scripts("Idle_Enter")
        return out

    def told(self, name):
        f = self.at / "play" / name
        return f.read_text().splitlines() if f.exists() else []

    def requests(self):
        return [json.loads(x) for x in self.told("requests")]


def offered(car):
    """check: the server is asked as the client asks it, and what it has is offered"""
    before = int(time.time())
    assert car.ask("check") == "offered" and car.state()["runs"] == "car-1", car.state()
    assert car.file("offer"), "no offer"
    offer = json.loads(car.file("offer"))
    assert offer["release"] == "car-2" and before <= offer["checked_at"] <= time.time() and offer.keys() == {"release", "checked_at"}
    assert car.requests() == [["POST", "/api/devices/v2/deployments/device/deployments/next", "Bearer " + TOKEN,
                               {"device_provides": {"device_type": "ivx-emu", "artifact_name": "car-1", "rootfs-image.ivx-bundle.version": 'a "b" = c\\d'}}]], car.requests()
    assert car.file("go") is None and "check-update" not in car.told("client"), "a check installs nothing"


def up_to_date(car):
    """nothing waits for the car: said so, and the former offer is gone"""
    car.ask("check")
    car.offers(None)
    assert car.ask("check") == "up_to_date" and json.loads(car.file("offer"))["release"] == ""
    assert car.ask("install car-2") == "failed" and car.file("go") is None


def no_agreement(car):
    """without an agreement the client does not go to its server"""
    car.ask("check")
    assert car.client("car-2") == "did not ask" and car.step() == "offered"


def agreed(car):
    """install: the client is woken, goes, and the agreed release goes in; what it did is over when the client is idle"""
    car.ask("check")
    assert car.ask("install car-2") == "downloading" and car.told("client")[-1] == "check-update", car.told("client")
    release, until = car.file("go").split()
    assert release == "car-2" and 1700 < int(until) - time.time() <= 1800
    assert (car.at / "run/ivx-update/go").stat().st_mode & 0o777 == 0o644
    assert car.client("car-2") == "installs"
    assert car.scripts("Idle_Enter") == 0 and car.file("go") is None and car.client("car-2") == "did not ask", "one agreement, one update"
    assert "start --no-block ivx-update-inventory.service" in car.told("systemctl")


def expired(car):
    """an agreement that ran out lets nothing through, and does not stand in the way of a new one"""
    car.ask("check")
    car.ask("install car-2")
    go = car.at / "run/ivx-update/go"
    go.write_text(f"car-2 {int(time.time()) - 1}\n")
    assert car.client("car-2") == "did not ask" and car.file("go") is None
    go.write_text(f"car-2 {int(time.time()) - 1}\n")
    assert car.ask("check") == "offered" and car.file("go") is None


def long_download(car):
    """an agreement that runs out during the download is still one"""
    car.ask("check")
    car.ask("install car-2")
    assert car.scripts("Sync_Enter") == 0
    (car.at / "run/ivx-update/go").write_text(f"car-2 {int(time.time()) - 1}\n")
    (car.at / "mender/modules/v3/payloads/0000/tree/header/artifact_name").write_text("car-2")
    assert car.ask("check") == "downloading" and car.scripts("Download_Leave") == 0


def another(car):
    """another release than the agreed one came: it fails, and why stays said"""
    car.ask("check")
    car.ask("install car-2")
    assert car.client("car-3") == "refused" and car.step() == "failed" and car.state()["reason"] == "not the release the person agreed to", car.state()
    assert car.file("go") is None


def not_offered(car):
    """install of what does not wait for the car"""
    car.ask("check")
    assert car.ask("install car-3") == "failed" and car.file("go") is None and "check-update" not in car.told("client")
    assert car.client("car-3") == "did not ask"


def nothing_there(car):
    """agreed, but the server gave nothing or was not reached: said, not `downloading` for ever"""
    car.ask("check")
    car.ask("install car-2")
    assert car.client(None) == "nothing" and car.step() == "failed" and car.file("go") is None


def other_module(car):
    """an update by one of Theia's modules, which say nothing of ours: done when the client has it as the car's release, else failed"""
    for runs, step in (("car-1", "failed"), ("car-2", "done")):
        car.ask("check")
        assert car.ask("install car-2") == "downloading" and car.client("car-2") == "installs"
        car.play(runs=runs)
        car.scripts("Idle_Enter")
        assert car.step() == step and car.state()["runs"] == runs, car.state()


def broken_off(car):
    """a download that breaks off before any module was called"""
    car.ask("check")
    car.ask("install car-2")
    car.scripts("Sync_Enter")
    car.scripts("Download_Error")
    assert car.step() == "failed" and "broke off" in car.state()["reason"]


def driving(car):
    """the agreement does not go around the parked hold"""
    car.ask("check")
    car.ask("install car-2")
    car.play(car="DRIVING")
    assert car.client("car-2") == "held" and car.file("go"), "asked again later, and the agreement stands"
    car.play(car="PARKED")
    assert car.client("car-2") == "installs"


def busy(car):
    """while an update is under way nothing else is begun"""
    car.ask("check")
    car.ask("install car-2")
    n = len(car.requests())
    assert car.ask("check") == "downloading" and len(car.requests()) == n
    assert car.client("car-2") == "installs"
    (car.at / "run/ivx-update/go").unlink()
    assert car.ask("check") == "downloading" and len(car.requests()) == n, "the client is at it"


def left_behind(car):
    """the client died before it said that it was done: after three hours that is over, but never while ivx-bundle lays something"""
    begun, lock = car.at / "run/ivx-update-own/begun", car.at / "var/lib/ivx/bundles/.lock"
    lock.parent.mkdir(parents=True)

    def died(hours):
        car.ask("check")
        assert car.ask("install car-2") == "downloading" and car.client("car-2") == "installs"
        os.utime(begun, (time.time() - hours * 3600,) * 2)

    died(2.9)
    n = len(car.requests())
    assert car.ask("check") == "downloading" and begun.exists() and len(car.requests()) == n
    os.utime(begun, (time.time() - 3.1 * 3600,) * 2)
    lock.touch()
    (car.at / "run/ivx-update/ask").write_text("check\n")
    car.sh("exec 9> /var/lib/ivx/bundles/.lock; flock 9; /usr/libexec/ivx-update/ask 9>&-")
    assert car.step() == "downloading" and begun.exists() and len(car.requests()) == n, "ivx-bundle was at it"
    (car.at / "run/ivx-update/ask").write_text("install car-9\n")
    car.sh("/usr/libexec/ivx-update/ask")
    assert not begun.exists() and car.file("go") is None and car.step() == "failed"
    assert "did not come to its end" in "\n".join(car.told("arguments")), "the old one is ended before the new word is heard"
    lock.unlink()
    died(3.1)
    assert car.ask("check") == "offered" and not begun.exists() and len(car.requests()) > n


def refusal_shows(car):
    """asked while an update is under way, and `state` says something else: then it says that one is"""
    car.ask("check")
    (car.at / "run/ivx-update-own/begun").write_text("car-2\n")
    assert car.step() == "offered" and car.ask("check") == "installing" and "last update" in car.state()["reason"]


def first_bundle(car):
    """a car without the System UI: nobody can be asked, so what the station sends goes in; but only parked, and only until the screen is there"""
    assert car.client("first-1") == "did not ask", "with the System UI a person is asked"
    car.ui(False)
    car.play(car="DRIVING")
    assert car.client("first-1") == "held"
    car.play(car="PARKED")
    assert car.client("first-1") == "installs" and car.file("go") is None and not (car.at / "run/ivx-update-own/begun").exists()
    car.ui(True)
    assert car.client("first-2") == "did not ask"
    for unit in ("ivx-update-first.timer", "ivx-update-first.service"):
        assert "\nConditionPathExists=!/usr/bin/ivx-system-ui\n" in car.texts[unit], unit
    recipe = next(FILES.parent.glob("ivx-update-modules_*.bb")).read_text()
    assert re.search(r'^SYSTEMD_SERVICE.*ivx-update-first[.]timer', recipe, re.M) and "ExecStart=/usr/bin/mender-update check-update\n" in car.texts["ivx-update-first.service"]


def no_path(car):
    """with the System UI there the door stays shut, whatever PATH Mender's client gives its scripts"""
    (car.at / "mender/modules/v3/payloads/0000/tree/header/artifact_name").write_text("first-1")
    for one in ("Sync_Enter_05_ivx_consent", "Download_Leave_50_ivx_same"):
        assert car.sh("PATH=/nowhere /bin/sh /etc/mender/scripts/" + one, False).returncode not in (0, 126, 127), one


def older_server(car):
    """a server without the newer way answers 404: it is asked the older way, as the client does, with this car's release and kind in the address; its own 404 is no answer, and no other answer is a reason to ask twice"""
    car.play(older="", name="a car&artifact_name=x#1")
    (car.at / "mender/device_type").write_text("device_type=ivx emu&x\n")
    assert car.ask("check") == "offered" and json.loads(car.file("offer"))["release"] == "car-2", car.state()
    assert [r[0] for r in car.requests()] == ["POST", "GET"] and car.requests()[1] == ["GET", "/api/devices/v1/deployments/device/deployments/next?artifact_name=a%20car%26artifact_name%3Dx%231&device_type=ivx%20emu%26x", "Bearer " + TOKEN, None], car.requests()
    car.offers(None)
    assert car.ask("check") == "up_to_date"
    car.play(code="404", answer="{}")
    assert car.ask("check") == "no_server" and "answered with 404" in car.state()["reason"] and len(car.requests()) == 6
    car.play(takes="eyJ.another.sig")
    assert car.ask("check") == "no_server" and {r[0] for r in car.requests()[6:]} == {"POST"}, "not signed in"
    (car.at / "play/older").unlink()
    for code in ("500", "403", "400"):
        car.play(takes=TOKEN, code=code)
        assert car.ask("check") == "no_server" and car.requests()[-1][0] == "POST", code


def no_server(car):
    """no way to the server, an answer that is none, a car that it does not know, a certificate that is not trusted, no sign-in"""
    assert car.ask("check", server=False) == "no_server" and car.state()["reason"] == "no way to it", car.state()
    for code, answer, why in (("500", "{}", "answered with 500"), ("200", "<html>", "cannot be read"), ("200", '{"artifact":{"artifact_name":"a b; c"}}', "cannot be read"), ("403", "{}", "does not know this car")):
        car.play(code=code, answer=answer)
        assert car.ask("check") == "no_server" and why in car.state()["reason"], car.state()
        assert car.file("offer") is None
    car.play(server=f"https://{ADDRESS}")
    cert = (car.at / "play/cert").read_text()
    assert car.sh("CURL_CA_BUNDLE=/etc/alternatives/README; export CURL_CA_BUNDLE; echo check > /run/ivx-update/ask; /usr/libexec/ivx-update/ask").returncode == 0 and "certificate" in car.state()["reason"], car.state()
    assert cert
    car.play(no_authd="")
    (car.at / "play/no.authd").rename(car.at / "play/no-authd")
    assert car.ask("check") == "no_server" and "not signed in" in car.state()["reason"]


def plain(car):
    """the token goes by TLS, or to mender-auth's proxy on this car and nowhere else: no other address gets it"""
    for server in (f"http://{ADDRESS}", f"http://{ADDRESS}:41001", "http://127.0.0.1.example.org:41001", "http://localhost.example.org:41001", "http://me@127.0.0.1:41001", "http://127.0.0.1:41001@example.org",
                   "http://localhost", "http://127.0.0.1", "http://127.0.0.1:", "http://127.0.0.1:0", "http://127.0.0.1:x", "http://127.0.0.1:410011", "http://127.0.0.1:41001/there", "http://127x0x0x1:41001",
                   "http://127.0.0.2:41001", "ftp://127.0.0.1:41001", "HTTP://127.0.0.1:41001", "x http://127.0.0.1:41001", "file:///play/answer", ""):
        car.play(server=server)
        assert car.ask("check") == "no_server" and "not signed in" in car.state()["reason"] and not car.requests(), server


def own_proxy(car):
    """mender-auth's own proxy is its server, by each of its names; with a new token it has another port; and the server itself by TLS"""
    for n, server in enumerate((PROXY, PROXY + "/", "http://localhost:41001", f"https://{ADDRESS}"), 1):
        car.play(server=server)
        assert car.ask("check") == "offered" and len(car.requests()) == n and car.requests()[-1][2] == "Bearer " + TOKEN, (server, car.state())
        assert car.sh("/usr/libexec/ivx-update/ask inventory").returncode == 0, server
        (car.at / "play/requests").write_text("".join(json.dumps(r) + "\n" for r in car.requests()[:n]))
    pattern = re.search(r"OF_THE_CAR='(.*)'", car.texts["ivx-update-station"])[1]
    assert subprocess.run(["grep", "-x", "-E", pattern], input="http://[::1]:41001\nhttp://x:41001\n", capture_output=True, text=True).stdout == "http://[::1]:41001\n"
    car.play(server=PROXY, takes="eyJ.second.sig", token_next="eyJ.second.sig", server_next="http://127.0.0.1:41002")
    assert car.ask("check") == "offered" and (car.at / "play/port").read_text() == "41002", car.state()


def signs_in(car):
    """a token that ran out: a new one is asked for, once, for the client's daemon does not go to the server any more"""
    car.play(takes="eyJ.second.sig", token_next="eyJ.second.sig")
    assert car.ask("check") == "offered" and [r[2] for r in car.requests()] == ["Bearer " + TOKEN, "Bearer eyJ.second.sig"]
    car.play(token="", takes="eyJ.third.sig", token_next="eyJ.third.sig")
    assert car.ask("check") == "offered", "none at all at first"
    car.play(takes="eyJ.fourth.sig")
    assert car.ask("check") == "no_server"


def no_client(car):
    """the client does not run: no agreement is left lying"""
    car.ask("check")
    (car.at / "play/no-client").touch()
    assert car.ask("install car-2") == "failed" and car.file("go") is None


def strange(car):
    """what is asked is one of two things and nothing else; a link is not read"""
    for word in ("", "install", "install ", "install a b", "install $(touch /play/ran)", "check; touch /play/ran", "install ../x", "inventory", "x" * 5000):
        car.ask(word)
        assert car.step() is None and not car.requests() and not (car.at / "play/ran").exists(), word
    (car.at / "play/word").write_text("check\n")
    (car.at / "run/ivx-update/ask").symlink_to("/play/word")
    car.sh("/usr/libexec/ivx-update/ask")
    assert car.step() is None and (car.at / "play/word").exists() and not (car.at / "run/ivx-update/ask").is_symlink()


def not_roots(car):
    """an agreement or an offer that UCM's user wrote, or linked, is none"""
    go = car.at / "run/ivx-update/go"
    text = f"car-2 {int(time.time()) + 900}\n"
    go.write_text(text)
    car.play(theias="/run/ivx-update/go")
    assert car.client("car-2") == "did not ask"
    (car.at / "mender/modules/v3/payloads/0000/tree/header/artifact_name").write_text("car-2")
    assert car.scripts("Download_Leave") == 1
    go.unlink()
    car.play(theias="", real=text.strip())
    go.symlink_to("/play/real")
    assert car.client("car-2") == "did not ask" and car.scripts("Download_Leave") == 1
    go.unlink()
    (car.at / "run/ivx-update/offer").write_text('{"release": "car-9"}')
    car.play(theias="/run/ivx-update/offer")
    assert car.ask("install car-9") == "failed" and car.file("go") is None


def links(car):
    """root writes through no link that UCM's user laid"""
    for n in ("state", "offer", "go"):
        (car.at / f"play/victim-{n}").write_text("mine")
        (car.at / "run/ivx-update" / n).symlink_to(f"/play/victim-{n}")
    car.ask("check")
    assert car.ask("install car-2") == "downloading"
    for n in ("state", "offer", "go"):
        assert (car.at / f"play/victim-{n}").read_text() == "mine" and not (car.at / "run/ivx-update" / n).is_symlink(), n


def nothing_told(car):
    """no token, link or address in any file, argument or message, whatever comes of it"""
    car.ask("check")
    car.ask("install car-2")
    car.client("car-3")
    car.sh("/usr/libexec/ivx-update/ask inventory")
    car.play(code="500")
    car.ask("check")
    car.ask("check", server=False)
    texts = {str(f): f.read_text() for d in ("run", "mender") for f in (car.at / d).rglob("*") if f.is_file()}
    texts |= {"the arguments": "\n".join(car.told("arguments")), "the messages": car.said}
    assert len(car.told("arguments")) > 10 and any("state" in t for t in texts)
    for where, text in texts.items():
        for what in (TOKEN, "first-token", "SECRET", ADDRESS, "/link/", "127.0.0.1:41001"):
            assert what not in text, f"{what} in {where}"


def inventory(car):
    """what the car has goes to the server without the client's daemon, and with no agreement; what fails is tried again"""
    car.play(code="200", answer="")
    assert car.sh("/usr/libexec/ivx-update/ask inventory").returncode == 0
    method, path, bearer, body = car.requests()[-1]
    assert (method, path, bearer) == ("PUT", "/api/devices/v1/inventory/device/attributes", "Bearer " + TOKEN)
    assert {x["name"]: x["value"] for x in body} == {"mac": ["1", "2"], "os": "IVX 1 = x", "mender_client_version": "5.2.1", "mender_client_version_provider": "external"}, body
    assert car.step() is None and "send-inventory" not in car.told("client")
    car.play(code="500")
    assert car.sh("/usr/libexec/ivx-update/ask inventory").returncode == 1


CATALOG = "GET /depot/v1/catalog?kind=plugin"
FILE = "GET /depot/v1/file/plugin/chess/1.1.0/x86_64/ivx-plugin-chess-1.1.0.x86_64.mender"


def station(car, says, server=True, before=""):
    (car.at / "play/says").write_text(says)
    r = car.sh(before + "/usr/libexec/ivx-update/station < /play/says", server)
    assert not r.stderr and TOKEN not in r.stdout and "SECRET" not in r.stderr, r
    return r.returncode, r.stdout


def catalogue(car):
    """a program of root's asks the depot: the status, and the whole body behind it; a refusal of the station is an answer too"""
    big = json.dumps({"schema": 1, "kind": "plugin", "assets": [{"name": "chess", "about": {"avatar": "A" * 3000000, "title": "a \\ b"}}]})
    car.play(code="200", answer=big)
    code, said = station(car, CATALOG + "\n")
    assert code == 0 and said.split("\n", 1)[0] == "200" and json.loads(said.split("\n", 1)[1]) == json.loads(big)
    assert car.requests() == [["GET", "/depot/v1/catalog?kind=plugin", "Bearer " + TOKEN, None]], car.requests()
    for answer in ("403", "404", "422", "503", "500"):
        car.play(code=answer, answer='{"detail": "x"}')
        code, said = station(car, CATALOG)
        assert (code, said.split()) == (0, [answer, '{"detail":', '"x"}']), said


def link(car):
    """of a redirection the link is given, and the one certificate where mender.conf names one; only to https at the address of mender.conf's ServerURL"""
    conf = car.at / "etc-mender/mender.conf"
    good = f"https://{ADDRESS}/depot-files/x.mender?X-Sig=SECRET%2Fa"
    car.play(code="302", answer="", link=good)
    assert station(car, FILE) == (5, ""), "no mender.conf"
    car.play(link="http://example.org/x")
    assert station(car, FILE) == (5, ""), "no mender.conf, and a link that is none"
    car.play(link=good)
    conf.write_text(json.dumps({"ServerURL": f"https://{ADDRESS}"}))
    assert station(car, FILE) == (0, f"302\n{good}\n")
    conf.write_text(json.dumps({"ServerURL": f"https://{ADDRESS}:443/", "ServerCertificate": "/etc/mender/station.crt"}))
    assert station(car, FILE) == (0, f"302\n{good}\nca /etc/mender/station.crt\n")
    conf.write_text(json.dumps({"Servers": [{"ServerURL": f"https://{ADDRESS}"}]}))
    assert station(car, FILE)[0] == 0
    for other in (good.replace("https", "http"), "https://192.0.2.2/x", f"https://{ADDRESS}.example.org/x", f"https://{ADDRESS}@example.org/x", f"https://me@{ADDRESS}/x", f"https://{ADDRESS}:8443/x", f"https://example.org/?{good}", "file:///etc/passwd"):
        car.play(link=other)
        assert station(car, FILE) == (5, ""), other
    assert len({r[1] for r in car.requests()}) == 1, "the link itself is not followed here: " + str(car.requests())


def asks_for_else(car):
    """what is not on its list is not asked for, whatever the letters are"""
    for says in ("", "\n", "GET", "GET ", "/depot/v1/catalog", "DELETE /depot/v1/catalog", "POST /depot/v1/catalog", "GET /api/management/v1/x", "GET /depot/v2/x", "GET /depot/v1/../../api/x", "GET /depot/v1/%2e%2E/x",
                 "GET /depot/v1//x", "GET /depot/v1/a%2Fb", 'GET /depot/v1/"\nurl = "http://x', "GET /depot/v1/a b", "GET https://example.org/depot/v1/x", "GET @example.org/depot/v1/x", "PUT /api/devices/v1/inventory/device/attributes/x",
                 "GET /depot/v1/" + "x" * 3000, "GET /depot/v1/catalog\n{not json"):
        assert station(car, says) == (6, "") and not car.requests() and not car.told("bus"), says
    greedy = re.search(r"^(?! *#).*\{\d*,\d{3,}\}", car.texts["ivx-update-station"], re.M)
    assert not greedy, f"grep takes some 100 MB for such a pattern, and the maps' service has 256 MB in all: {greedy[0]}"


def station_away(car):
    """it ends by a number: no way there, a certificate that is not trusted, not signed in, too slow"""
    assert station(car, CATALOG, server=False) == (4, "")
    car.play(server=f"https://{ADDRESS}")
    assert station(car, CATALOG, before="export CURL_CA_BUNDLE=/etc/alternatives/README; ") == (5, "")
    car.play(server=PROXY, slow="15")
    text = car.at / "libexec/station"
    text.write_text(car.texts["ivx-update-station"].replace("\nIN=60 ", "\nIN=5 "))
    began = time.time()
    assert station(car, CATALOG) == (4, "") and time.time() - began < 11
    (car.at / "play/slow").unlink()
    (car.at / "play/slow-bus").touch()
    car.play(token="")
    assert station(car, CATALOG) == (4, ""), "the time went by with the token: that is not `not signed in`"
    (car.at / "play/slow-bus").unlink()
    text.write_text(car.texts["ivx-update-station"])
    (car.at / "play/no-authd").touch()
    assert station(car, CATALOG) == (3, "")


def one_at_a_time(car):
    """the token ran out, and three programs ask at once: one new token is asked for, and all three have their answer"""
    car.play(takes="eyJ.second.sig", token_next="eyJ.second.sig", code="200", answer="{}", says=CATALOG, slow="0.4")         # so that all three have the old one
    r = car.sh("for i in 1 2 3; do /usr/libexec/ivx-update/station < /play/says > /play/out$i & p=\"${p:-} $!\"; done; wait $p")
    assert [(car.at / f"play/out{i}").read_text().split() for i in (1, 2, 3)] == [["200", "{}"]] * 3, car.said
    assert car.told("bus").count("FetchJwtToken") == 1, car.told("bus")


def ucm_told(car):
    """UCM's parameters name the folder that is made and that the helper reads; a Theia without the parameter is refused, its file left as it was"""
    layer = FILES.parents[2]
    recipe = (layer / "recipes-theia/theia-rig/theia-rig_0.3.bb").read_text()
    assert "/../../scripts/ucm-image-dir.py" in recipe and "python3 ${UCM_IMAGE_DIR} $t/config/ucm.json" in recipe
    f = car.at / "ucm.json"
    old = {"nodes": {"ucm_daemon": {"go_budget_s": 2100, "image_dir": ""}}, "package": "system.services.ucm"}
    f.write_text(json.dumps(old))
    run = lambda: subprocess.run([sys.executable, layer / "scripts/ucm-image-dir.py", f], capture_output=True, text=True)  # noqa: E731
    assert run().returncode == 0
    new = json.loads(f.read_text())
    folder = new["nodes"]["ucm_daemon"].pop("image_dir")
    del old["nodes"]["ucm_daemon"]["image_dir"]
    assert new == old, "something else was changed"
    assert f"AT={folder}\n" in car.texts["ivx-update-ask"] and f"d {folder} 1770 root ivx-update -\n" in (FILES / "ivx-update.conf").read_text(), folder
    f.write_text(json.dumps(old))
    assert run().returncode != 0 and json.loads(f.read_text()) == old


def words(car):
    """a reason of any length and kind is one line that UCM can hold; the first reason stays"""
    for a in ("'a\nb\"c\\\\ \t\303\251" + "x" * 400 + "'",):
        assert car.sh(f"/usr/libexec/ivx-update/step failed {a} r1", False).returncode == 0
        s = car.state()
        assert s["runs"] == "r1" and len(s["reason"].encode()) <= 250 and re.fullmatch("[ -~]+", s["reason"]) and s.keys() == {"step", "runs", "reason", "at"}, s
    first = car.state()["reason"]
    car.sh("/usr/libexec/ivx-update/step back later; /usr/libexec/ivx-update/step over later", False)
    assert car.state()["reason"] == first
    car.sh("/usr/libexec/ivx-update/step done; /usr/libexec/ivx-update/step over later", False)
    assert car.step() == "done"
    car.sh("/usr/libexec/ivx-update/step back later", False)
    assert car.step() == "failed"
    assert not list((car.at / "run/ivx-update-own").iterdir()), "something is left"


CASES = {f.__name__: f for f in (offered, up_to_date, no_agreement, agreed, expired, long_download, another, not_offered, nothing_there, other_module, broken_off, driving, busy, left_behind, refusal_shows, first_bundle, no_path, older_server, no_server, plain, own_proxy, signs_in, no_client, strange,
                                 not_roots, links, nothing_told, inventory, ucm_told, words, catalogue, link, asks_for_else, station_away, one_at_a_time)}

# Each rule taken away: (the file, what is replaced, by what, the case that must see it)
ASK, STATION, STEP, CONSENT, SAME, FAILED, _OVER = "ivx-update-ask", "ivx-update-station", "ivx-update-step", SCRIPTS[0], SCRIPTS[2], SCRIPTS[3], SCRIPTS[4]
CONTROLS = [
    (CONSENT, "[ -f $go ] && [ ! -L $go ] && [ \"$(stat -c %u $go)\" = 0 ] || exit 1", "[ -f $go ] || exit 0", "no_agreement"),
    (CONSENT, '[ "$(stat -c %u $go)" = 0 ]', "true", "not_roots"),
    (CONSENT, "[ ! -L $go ]", "true", "not_roots"),
    (CONSENT, '[ "$until" -gt "$(date +%s)" ] 2>/dev/null', "true", "expired"),
    (CONSENT, 'echo "$release" > /run/ivx-update-own/begun', ":", "nothing_there"),
    (SAME, '[ "$is" = "$release" ]', "true", "another"),
    (SAME, '[ "$(stat -c %u $go)" != 0 ]', "false", "not_roots"),
    (SAME, "[ -L $go ]", "false", "not_roots"),
    (SAME, '/usr/libexec/ivx-update/step failed "not', ': "not', "another"),
    (FAILED, "/usr/libexec/ivx-update/step back", ":", "broken_off"),
    (FAILED, "step back", "step failed", "another"),
    (_OVER, "rm -f /run/ivx-update/go /run/ivx-update-own/begun", ":", "agreed"),
    (_OVER, '/usr/libexec/ivx-update/step done "" "$release"', ":", "other_module"),
    (_OVER, '!= "$release" ]', '= "" ]', "other_module"),
    (_OVER, "/usr/libexec/ivx-update/step over", ":", "nothing_there"),
    (_OVER, "systemctl start", ": start", "agreed"),
    (ASK, '[ "$1" = "$offer" ]', "true", "not_offered"),
    (ASK, '! roots "$AT/offer" ||', "", "not_roots"),
    (ASK, 'mv -T -f "$OWN/$1" "$AT/$1"', 'cat "$OWN/$1" > "$AT/$1"', "links"),
    (STEP, 'mv -T -f "$new" "$AT/state"', 'cat "$new" > "$AT/state"', "links"),
    ("Sync_Enter_05_ivx_consent", "[ -x /usr/bin/ivx-system-ui ] || exit 0", "true", "first_bundle"),
    ("Sync_Enter_05_ivx_consent", "[ -x /usr/bin/ivx-system-ui ] || exit 0", "exit 0", "first_bundle"),
    ("Download_Leave_50_ivx_same", "[ -x /usr/bin/ivx-system-ui ] || exit 0", "true", "first_bundle"),
    ("Sync_Enter_05_ivx_consent", "[ -x /usr/bin/ivx-system-ui ]", "command -v ivx-system-ui > /dev/null", "no_path"),
    ("Download_Leave_50_ivx_same", "[ -x /usr/bin/ivx-system-ui ]", "command -v ivx-system-ui > /dev/null", "no_path"),
    ("ivx-update-first.timer", "ConditionPathExists=!", "ConditionPathExists=", "first_bundle"),
    (ASK, "if under_way; then", "if false; then", "busy"),
    (ASK, "if left_behind; then", "if false; then", "left_behind"),
    (ASK, '-gt "$LEFT" ] || return 1', '-gt "$LEFT" ] || true', "left_behind"),
    (ASK, '[ ! -e "$LAYS" ] || flock -n "$LAYS" true 2>/dev/null', "true", "left_behind"),
    (ASK, '"$STEP" over "the update did not', ': "the update did not', "left_behind"),
    (ASK, '"$STEP" installing', ": installing", "refusal_shows"),
    (ASK, '[ ! -e "$OWN/begun" ] || return 0', "", "busy"),
    (ASK, '[ "$until" -gt "$(date +%s)" ] 2>/dev/null', "true", "expired"),
    (ASK, "        204) release= ;;\n", "", "up_to_date"),
    (ASK, "| put offer", "| cat > /dev/null", "offered"),
    (ASK, 'printf %s "$release" | grep -q -x -E "$NAME" ||', "true ||", "no_server"),
    (STATION, "35 | 51 | 58 | 59 | 60 | 77)", "35)", "no_server"),
    (STATION, '-x -E "https://', '-x -E "https?://', "plain"),
    (STATION, "|$OF_THE_CAR", "", "own_proxy"),
    (ASK, '    if [ "$code" = 404 ]; then', "    if false; then", "older_server"),
    (ASK, '(.device_type // "" | @uri)', '(.device_type // "")', "older_server"),
    (ASK, '(.artifact_name // "" | @uri)', '(.artifact_name // "")', "older_server"),
    (ASK, '    if [ "$code" = 404 ]; then', '    if [ "$code" != 200 ] && [ "$code" != 204 ]; then', "older_server"),
    (STATION, "OF_THE_CAR='http://(127[.]0[.]0[.]1|localhost|", "OF_THE_CAR='http://([^/]*|", "plain"),
    (STATION, ":[1-9][0-9]{0,4}/?'", "(:[1-9][0-9]{0,4})?/?'", "plain"),
    (STATION, ":[1-9][0-9]{0,4}/?'", ":[1-9][0-9]{0,4}.*'", "plain"),
    (STATION, "127[.]0[.]0[.]1", "127.0.0.1", "plain"),
    (STATION, "http://(127", "http://.*(127", "plain"),
    (STATION, '--proto "=${server%%:*}"', "--proto =https", "own_proxy"),
    (STATION, '[ "$code" = 401 ] && [ $try = first ] || break', "break", "signs_in"),
    (STATION, 'known || other "" || without', "known || without", "signs_in"),
    (ASK, 'rm -f "$AT/go"; "$STEP" failed', '"$STEP" failed', "no_client"),
    (ASK, 'grep -q -x -E "check|install $NAME"', 'grep -q -E "check|install $NAME"', "strange"),
    (ASK, '[ -L "$AT/ask" ]', "false", "strange"),
    (STATION, "-K - 2>/dev/null", "-K - -A \"$token\" 2>/dev/null", "nothing_told"),
    (ASK, 'answer=$(printf \'%s\\n\' "$is" | sed 1d)', 'answer=$(printf \'%s\\n\' "$is" | sed 1d | tee "$OWN/answer")', "nothing_told"),
    (STATION, '[ "$(at "$link")" = "$home" ]', "true", "link"),
    (STATION, '[ -n "$home" ] &&', "", "link"),
    (STATION, "s#^https://(", "s#^https?://(", "link"),
    (STATION, "| sed 's/:443$//'", "", "link"),
    (STATION, '[ -z "$ca" ] || echo "ca $ca"', ":", "link"),
    (STATION, "// .Servers[0].ServerURL", "", "link"),
    (STATION, '    *) exit 6 ;;\nesac\nbody', '    *) ;;\nesac\nbody', "asks_for_else"),
    (STATION, "*..* | *//* | *%2[eEfF]*", "*//* | *%2[eEfF]*", "asks_for_else"),
    (STATION, "*..* | *//* | *%2[eEfF]*", "*..* | *%2[eEfF]*", "asks_for_else"),
    (STATION, "*..* | *//* | *%2[eEfF]*", "*..* | *//*", "asks_for_else"),
    (STATION, "[ ${#path} -le 2000 ] && ", "", "asks_for_else"),
    (STATION, "-E '[!-~]+'", "-E '[!-~]{1,4000}'", "asks_for_else"),
    (STATION, 'without() { time=$(left) || exit 4; ', 'without() { ', "station_away"),
    (STATION, '--max-time "$time"', "--max-time 30", "station_away"),
    (STATION, '|| [ "$token" = "$1" ]; then', "|| true; then", "one_at_a_time"),
    (STATION, "--max-filesize 16000000", "--max-filesize 1000000", "catalogue"),
    (ASK, 'reason="no way to it"', 'reason="no way to $server"', "nothing_told"),
    (ASK, "(if length == 1 then .[0].value else map(.value) end)", ".[0].value", "inventory"),
    (ASK, '[ "$code" = 200 ] || { say "no inventory', 'true || { say "no inventory', "inventory"),
    (ASK, "AT=/run/ivx-update\n", "AT=/run/ivx-updates\n", "ucm_told"),
    (STEP, "tr -c ' -~' ' '", "cat", "words"),
    (STEP, "| cut -c 1-250", "", "words"),
    (STEP, '"back failed") exit 0', '"no") exit 0', "words"),
]


def run(name, texts):
    """(None or what is wrong, what was said)"""
    with tempfile.TemporaryDirectory() as t:
        car = None
        try:
            car = Car(pathlib.Path(t), texts)
            CASES[name](car)
            return None, car.said
        except (AssertionError, OSError, ValueError, subprocess.TimeoutExpired) as e:
            return f"{type(e).__name__}: {e}"[:500], car.said if car else ""


def main():
    if sys.argv[1:]:
        wrong, said = run(sys.argv[1], TEXTS)
        print(said, wrong or "PASS", sep="\n")
        return bool(wrong)
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        for name, (wrong, _) in zip(CASES, pool.map(lambda n: run(n, TEXTS), CASES)):
            bad += bool(wrong)
            print("FAIL" if wrong else "PASS", name, "-", CASES[name].__doc__, wrong or "")
        for f, a, _, _ in CONTROLS:
            assert TEXTS[f].count(a) == 1, f"{TEXTS[f].count(a)} times in {f}: {a}"
        for (f, a, _, case), (wrong, _) in zip(CONTROLS, pool.map(lambda c: run(c[3], TEXTS | {c[0]: TEXTS[c[0]].replace(c[1], c[2])}), CONTROLS)):
            bad += not wrong
            print("seen" if wrong else "NOT SEEN", f"by {case} without:", a.strip().split("\n")[0][:80], "|", (wrong or "")[:110])
    print("ALL GOOD" if not bad else f"{bad} WRONG")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
