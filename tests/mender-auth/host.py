"""The image's own mender-auth as the car starts it: the update server's link is not in what it says, and a refused sign-in is.

    python3 host.py RPMS

RPMS is the build's deploy/rpm/corei7_64. The program runs here from its package, with the image's libc, on a D-Bus of the test's own and
against a played update server (TLS) on this machine: signed in twice, then refused. The control: as its own unit starts it, the link is there.
Needs dbus-daemon, busctl and openssl.
"""
import http.server
import json
import os
import pathlib
import shlex
import ssl
import subprocess
import sys
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
LAYER = HERE.parent.parent
sys.path.insert(0, str(HERE.parent / "ivx-engine"))
import host as engine_test   # noqa: E402  the engine test's way of finding the image's packages

PACKAGES = (*engine_test.BASE, "mender-auth", "libdbus-1-3", "boost-log", "libboost-thread1.90.0", "libboost-filesystem1.90.0")
UNITS = "usr/lib/systemd/system"
WANTED = ["ExecStart=", "ExecStart=/usr/bin/mender-auth --log-level warning daemon"]
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><listen>unix:path=%s</listen><auth>EXTERNAL</auth><policy context="default"><allow own="*"/><allow send_destination="*"/><allow receive_sender="*"/></policy></busconfig>"""


def lines(text):
    return [x.strip() for x in text.splitlines() if x.strip() and x[0] not in "#["]


class Server(http.server.BaseHTTPRequestHandler):
    good, asked = True, 0

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        Server.asked += 1
        said = b"eyJ.token.sig" if Server.good else b'{"error":"dev auth: unauthorized"}'
        self.send_response(200 if Server.good else 401)
        self.send_header("Content-Length", str(len(said)))
        self.end_headers()
        self.wfile.write(said)

    def log_message(self, *a):
        pass


def main():
    rpms = pathlib.Path(sys.argv[1]).resolve()
    wrong = 0

    def check(what, good, said=""):
        nonlocal wrong
        wrong += not good
        print(("PASS " if good else "FAIL ") + what + ("" if good else ": " + " ".join(str(said).split())[-900:]), flush=True)

    ours = (LAYER / "recipes-mender/mender/files/ivx-quiet.conf").read_text()
    recipe = (LAYER / "recipes-mender/mender/mender_%.bbappend").read_text()
    check("the drop-in says how mender-authd starts, and nothing else", lines(ours) == WANTED, ours)
    check("it is laid for mender-authd", "/mender-authd.service.d/ivx-quiet.conf" in recipe, recipe)
    others = [str(f.relative_to(LAYER)) for d in LAYER.glob("recipes-*") for f in d.rglob("*") if f.is_file() and ("mender-updated.service.d" in f.read_text(errors="replace") or "DaemonLogLevel" in f.read_text(errors="replace"))]
    check("nothing in this layer changes mender-updated's unit or the level of both", not others, others)

    with tempfile.TemporaryDirectory() as tmp:
        at = pathlib.Path(tmp)
        root = at / "root"
        root.mkdir()
        for name in PACKAGES + ("mender-update",):
            cpio = subprocess.run(["rpm2cpio", engine_test.package([rpms], name)], check=True, capture_output=True).stdout
            subprocess.run(["cpio", "-idmu", "--quiet"], cwd=root, input=cpio, check=True)
        own = [x for x in lines((root / UNITS / "mender-authd.service").read_text()) if x.startswith("ExecStart")]
        updated = [x for x in lines((root / UNITS / "mender-updated.service").read_text()) if x.startswith("ExecStart")]
        check("the client's own unit starts it as we do, but for the level", own == [WANTED[1].replace("--log-level warning ", "")], own)
        check("mender-updated's own unit says no level", updated == ["ExecStart=/usr/bin/mender-update daemon"], updated)

        plain = {"PATH": os.environ["PATH"], "OPENSSL_CONF": "/dev/null"}
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", at / "key", "-out", at / "cert", "-days", "2",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost", "-config", "/etc/ssl/openssl.cnf"], check=True, capture_output=True, env={"PATH": os.environ["PATH"]})
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(at / "cert", at / "key")
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        link = f"https://localhost:{server.server_port}"

        def signs_in(start):
            """what it said when it was started so: signed in, signed in again, refused; and the token that D-Bus had each time"""
            d = pathlib.Path(tempfile.mkdtemp(dir=at))
            for n in ("etc", "store"):
                (d / n).mkdir()
            (d / "etc/mender.conf").write_text(json.dumps({"ServerURL": link, "ServerCertificate": str(at / "cert")}))
            subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", d / "store/mender-agent.pem"], env=plain, check=True, capture_output=True)
            (d / "bus.conf").write_text(BUS % (d / "bus"))
            address = f"unix:path={d}/bus"
            env = plain | {"MENDER_CONF_DIR": str(d / "etc"), "MENDER_DATA_DIR": str(root / "usr/share/mender"), "MENDER_DATASTORE_DIR": str(d / "store"), "DBUS_SYSTEM_BUS_ADDRESS": address}
            words = shlex.split(start.removeprefix("ExecStart="))
            lib = root / "usr/lib"
            bus = subprocess.Popen(["dbus-daemon", "--nofork", "--config-file", d / "bus.conf"], stderr=subprocess.DEVNULL)
            with open(d / "said", "w") as out:
                program = subprocess.Popen([lib / "ld-linux-x86-64.so.2", "--library-path", lib, str(root) + words[0], *words[1:]], env=env, stdout=out, stderr=out)

            def call(method):
                r = subprocess.run(["busctl", "--address", address, "--json=short", "call", "io.mender.AuthenticationManager", "/io/mender/AuthenticationManager", "io.mender.Authentication1", method],
                                   capture_output=True, text=True)
                return json.loads(r.stdout)["data"] if r.returncode == 0 else None

            def until(what):
                end = time.monotonic() + 15
                while not (got := what()) and time.monotonic() < end:
                    time.sleep(0.1)
                return got
            tokens = []
            try:
                until(lambda: call("GetJwtToken"))
                for good in (True, True, False):
                    Server.good, was = good, Server.asked
                    call("FetchJwtToken")
                    until(lambda: Server.asked > was)
                    time.sleep(1)
                    tokens.append((call("GetJwtToken") or ["no answer"])[0])
            finally:
                program.terminate()
                program.wait(20)
                bus.terminate()
                bus.wait(20)
            return (d / "said").read_text(), tokens

        said, tokens = signs_in(WANTED[1])
        check("as the car starts it, it signs in, again, and has no token when it is refused", tokens == ["eyJ.token.sig", "eyJ.token.sig", ""], (tokens, said))
        check("the server's link and name are in nothing that it says, nor the token", not any(x in said for x in ("://", "localhost", "eyJ")), said)
        check("a refused sign-in is told", said.count("Failed to fetch new token") == 1, said)
        print("  what it says then: " + " | ".join(said.splitlines())[:600])
        said, tokens = signs_in(own[0])
        check("control: as its own unit starts it, the link is there, three times", tokens[0] == "eyJ.token.sig" and said.count(link) >= 3, (tokens, said))
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
