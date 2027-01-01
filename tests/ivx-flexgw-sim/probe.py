"""The probe on the build machine, with the Databroker itself: the laptop's door, the relay, what goes back by itself, the one writer.

    python3 probe.py IVX-PROBE DATABROKER VSS.json

IVX-PROBE: ivx-flexgw-sim built with -DIVX_PROBE=ON. Each may be a command of several words. No TIPC here: the route is tried in a guest.
"""
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

PROBE, BROKER, VSS = shlex.split(sys.argv[1]), shlex.split(sys.argv[2]), sys.argv[3]
DOOR, SPEED, MOVING, TRUNK, AIR = "Vehicle.Cabin.Door.Row1.DriverSide.IsOpen", "Vehicle.Speed", "Vehicle.IsMoving", "Vehicle.Body.Trunk.Rear.IsOpen", "Vehicle.Exterior.AirTemperature"
LAT, LON, LOCK = "Vehicle.CurrentLocation.Latitude", "Vehicle.CurrentLocation.Longitude", "Vehicle.Cabin.Door.Row1.DriverSide.IsLocked"
passed = 0


def ok(what, good, seen=""):
    global passed
    if not good:
        sys.exit(f"FAIL {what}: {seen}")
    passed += 1
    print("PASS", what)


def wait(what, seconds=10):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if what():
            return True
        time.sleep(0.05)
    return False


class Laptop:
    """One that comes by the relay, as ssh starts it: its output and input are all it has."""
    def __init__(self, env=None):
        self.p = subprocess.Popen([*PROBE, "--relay", door], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        self.first, self.seq = json.loads(self.p.stdout.readline()), 0

    def say(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def ask(self, op, **more):
        self.seq += 1
        r = self.say(json.dumps({"op": op, "seq": self.seq, **more}))
        assert r["seq"] == self.seq, r
        return r

    def values(self):
        return self.ask("read")["values"]

    def leave(self):
        self.p.stdin.close()
        self.p.wait(5)


class Spy:
    """Between the probe and its Databroker: which calls go by. gRPC's own are plain words on an open line."""
    def __init__(self, to):
        self.to, self.calls, self.srv = to, set(), socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            one = self.srv.accept()[0]
            try:
                other = socket.create_connection(("127.0.0.1", self.to))
            except OSError:
                one.close()
                continue
            for a, b, heard in ((one, other, True), (other, one, False)):
                threading.Thread(target=self.carry, args=(a, b, heard), daemon=True).start()

    def carry(self, a, b, heard):
        last = b""
        try:
            while chunk := a.recv(65536):
                if heard:
                    self.calls |= {m.decode() for m in re.findall(rb"kuksa\.val\.v[12]\.VAL/[A-Za-z]+", last + chunk)}
                    last = chunk[-64:]
                b.sendall(chunk)
        except OSError:
            pass
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def start(*more):
    log = open(here / "probe.log", "a")
    return subprocess.Popen([*PROBE, "--port", "", "--dbc", "", "--ca", "", "--token", "", "--broker", f"127.0.0.1:{spy.port}", "--start", str(here / "start.json"),
                             "--door", door, "--car", str(car), "--lock", str(here / "lock"), *more], stderr=log)


with tempfile.TemporaryDirectory() as folder:
    here, door, car = Path(folder), f"{folder}/door", Path(folder, "car")
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
    spy = Spy(port)
    log = lambda: (here / "probe.log").read_text()
    car.write_text("area 1 2\ncar driving\n")
    (here / "start.json").write_text(json.dumps({SPEED: 0, MOVING: False, DOOR: False, AIR: 12.0, LAT: 1.5, LON: 2.5}))
    shutil.copy("/bin/sleep", here / "vehicle-standin"), shutil.copy("/bin/sleep", here / "ivx-flexgw-sim")
    going = [subprocess.Popen([*BROKER, "--insecure", "--address", "127.0.0.1", "--port", str(port), "--vss", VSS], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
             subprocess.Popen([str(here / "vehicle-standin"), "600"])]
    try:
        image = subprocess.Popen([str(here / "ivx-flexgw-sim"), "600"])
        going += [image, probe := start()]
        ok("while the image's own stand-in runs, it waits and says so", wait(lambda: "the image's own stand-in runs" in log()) and not os.path.exists(door), log())
        image.kill(), image.wait()
        ok("and begins when that is gone", wait(lambda: os.path.exists(door) and "start values: 6" in log()), log())
        ok("a car left driving is parked at the start", car.read_text() == "area 1 2\ncar parked\n", car.read_text())
        ok("the door is for its owner and group alone", os.stat(door).st_mode & 0o777 == 0o660, oct(os.stat(door).st_mode))

        poor = subprocess.Popen([*PROBE, "--port", "", "--ca", "", "--token", str(here / "token"), "--door", f"{folder}/poor", "--lock", str(here / "poor")],
                                stderr=subprocess.PIPE, text=True)
        going.append(poor)
        said = poor.stderr.readline()
        time.sleep(2.5)
        ok("without its token it says so and waits, and opens no door", "no right" in said and poor.poll() is None and not os.path.exists(f"{folder}/poor"), said)
        (here / "token").write_text("x")
        ok("and begins when it has it", wait(lambda: os.path.exists(f"{folder}/poor")))
        poor.kill()

        a = Laptop()
        ok("it greets, unasked", a.first["op"] == "hello" and a.first["gateway"] == "ivx-probe" and "vss" not in a.first, a.first)
        ok("the start values are there", wait(lambda: a.values()[AIR] == 12), a.values())
        v = a.values()
        ok("read: 23 signals, and no place among them", len(v) == 23 and not [p for p in v if "CurrentLocation" in p and "FixType" not in p], v)
        b = Laptop()
        ok("a second laptop is told so, and sent away", b.first["op"] == "error" and "another laptop" in b.first["error"] and b.p.wait(5) == 0, b.first)

        r = a.ask("vss", values={TRUNK: True, AIR: -8, LOCK: False, SPEED: 999}, term_ms=3600000)
        ok("what is not its own, or out of range, is refused; the rest is taken", sorted(r["accepted"]) == [TRUNK, AIR] or sorted(r["accepted"]) == sorted([TRUNK, AIR]) and sorted(r["rejected"]) == sorted([LOCK, SPEED]), r)
        ok("the answer tells nothing else of the car", set(r) <= {"op", "seq", "accepted", "rejected", "unknown", "clamped", "follows"}, r)
        ok("sent is held", a.values()[TRUNK] is True and a.values()[AIR] == -8, a.values())
        t = time.monotonic()
        ok("an hour is 3 seconds: then it is as before", wait(lambda: a.values()[AIR] == 12, 5) and 2 < time.monotonic() - t < 4.5, time.monotonic() - t)
        ok("and no value where there was none", a.values()[TRUNK] is None, a.values())

        for op in ("catalog", "state", "get", "feed", "actuators", "set", "raw", "heard", "as_car", "", None, 7):
            r = a.ask(op)
            assert r["op"] == "error" and r["error"].startswith("unknown op"), (op, r)   # those words the dashboard forgives: no drive without them
        ok("the gateway's other questions are refused", True)
        ok("no JSON", a.say("}{")["op"] == "error" and a.say("[1]")["op"] == "error" and a.say('{"op":{"a":1},"seq":"x"}')["op"] == "error")
        ok("the line still serves", a.ask("hello")["op"] == "hello")
        ok("a route without Navigation is an error, in words", a.ask("route")["op"] == "error")

        r = a.ask("vss", values={SPEED: 50, LAT: 3.5, LON: 4.5})
        ok("it moves when it has a speed", a.values()[MOVING] is True and a.values()[SPEED] == 50, r)
        a.ask("release", paths=[SPEED])
        ok("released: it stands, at once", a.values()[SPEED] == 0 and a.values()[MOVING] is False, a.values())

        ok("the car's state", a.ask("car")["state"] == "parked" and a.ask("car", state="driving")["state"] == "driving" and "car driving" in car.read_text())
        ok("another word is refused", a.ask("car", state="fly")["op"] == "error" and "car driving" in car.read_text())
        for _ in range(8):
            time.sleep(0.5), a.ask("read")
        ok("it stays while the laptop is heard", "car driving" in car.read_text())
        a.ask("vss", values={DOOR: True, SPEED: 30})
        t = time.monotonic()
        ok("3 s after the last word, the line still open, the car is parked", wait(lambda: "car parked" in car.read_text(), 6) and time.monotonic() - t > 2.5, time.monotonic() - t)
        ok("with its door shut, and standing", a.values()[DOOR] is False and a.values()[SPEED] == 0, a.values())

        sees = open(here / "sees", "w")
        eye = subprocess.Popen([*PROBE, "--ca", "", "--token", "", "--broker", f"127.0.0.1:{port}", "--watch", LAT, LON], stdout=sees, stderr=subprocess.DEVNULL)
        going.append(eye)
        time.sleep(7.5)
        eye.kill(), sees.close()
        said = (here / "sees").read_text()
        ok("where it stands it goes on saying, with no laptop: a place of long ago is none", said.count("3.5") >= 3 and said.count("4.5") >= 3 and "null" not in said, said)
        a.leave()
        a = Laptop()

        W = "Vehicle.Cabin.Door.Row2.DriverSide.Window."
        r = a.ask("vss", values={W + "Position": 50})
        ok("a window half down: the car says that it is open", r["follows"] == {W + "IsOpen": True}, r)
        ok("who sets a door says nothing of a window", a.ask("vss", values={DOOR: False})["follows"] == {})
        r = a.ask("vss", values={W + "IsOpen": True})
        ok("but nobody at this door sets that by hand", W + "IsOpen" in r["rejected"], r)
        a.values()
        t = time.monotonic()  # that read was its last word
        e = Laptop()
        ok("meanwhile its place is its own", e.first["op"] == "error")
        ok("10 s after it, the line is cut", a.p.wait(12) == 0 and 9 < time.monotonic() - t < 11.5, time.monotonic() - t)
        a = Laptop()
        ok("and the next one comes in", a.first["op"] == "hello", a.first)

        a.ask("car", state="ready"), a.ask("vss", values={DOOR: True})
        a.p.kill(), a.p.wait()
        ok("the same when ssh ends", wait(lambda: "car parked" in car.read_text(), 6))
        c = Laptop(env={**os.environ, "SSH_ORIGINAL_COMMAND": "sh -i"})
        ok("the next laptop comes in; the ssh client's words change nothing", c.first["op"] == "hello" and c.values()[DOOR] is False, c.first)
        c.p.stdin.write("x" * 200000), c.p.stdin.flush()
        ok("a line without end closes the door behind it", c.p.wait(10) == 0)
        d = Laptop()
        ok("and the probe serves on", d.first["op"] == "hello" and probe.poll() is None, d.first)
        d.leave()
        V = "kuksa.val.v"
        ok("it says and reads, and asks the vehicle for nothing: no Actuate", spy.calls == {V + c for c in (
            "1.VAL/Set", "1.VAL/Subscribe", "2.VAL/GetServerInfo", "2.VAL/GetValues", "2.VAL/ListMetadata", "2.VAL/OpenProviderStream")}, spy.calls)
        r = subprocess.run([*PROBE, "--request", "v2", DOOR, "true"], capture_output=True, text=True, timeout=10)
        ok("nor has it a word for that", r.returncode == 2 and "--request" not in r.stderr.split("\n", 1)[1], r)
        two = start()
        going.append(two)
        ok("a second probe waits for the first", wait(lambda: "another probe runs" in log()) and two.poll() is None)
        ok("no value and no place in the log", not any(x in log() for x in ("3.5", "4.5", "2.5", "-8", "true")), log())
        gone = subprocess.run([*PROBE, "--relay", f"{folder}/none"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        ok("no probe there: the laptop is told", json.loads(gone.stdout)["error"] == "the probe is not running on this unit", gone)
    finally:
        for p in going:
            p.kill()
print(f"{passed} passed")
