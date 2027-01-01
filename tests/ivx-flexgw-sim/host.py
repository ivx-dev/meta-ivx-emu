"""The stand-in on the build machine, with the Databroker itself: samples in one message, terms, refusals, what moves.

    python3 host.py IVX-FLEXGW-SIM DATABROKER VSS.json

The Python is one with grpcio and kuksa-client, as the emulator has.
"""
import base64
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import grpc
from kuksa.val.v2 import types_pb2, val_pb2, val_pb2_grpc

GATEWAY, BROKER, VSS = sys.argv[1:]
REPEAT = 3  # seconds: its own default
AT = "Vehicle.CurrentLocation."
START = Path(__file__).parents[2] / "recipes-ivx/ivx-flexgw-sim/files/flexgw-start.json"


def free():
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


def wait(what, seconds=8):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if what():
            return True
        time.sleep(0.02)
    return False


class Link:
    def __init__(self, port):
        assert wait(lambda: self._open(port)), "the stand-in does not listen"
        self.lines = self.sock.makefile("r")
        self.seq = 0

    def _open(self, port):
        try:
            self.sock = socket.create_connection(("127.0.0.1", port))
            return True
        except OSError:
            return False

    def ask(self, **message):
        self.seq += 1
        self.sock.sendall((json.dumps({**message, "seq": self.seq}) + "\n").encode())
        for line in self.lines:
            answer = json.loads(line)
            if answer.get("seq") == self.seq:
                assert answer["op"] != "error", answer
                return answer


def refused(link, _):
    assert wait(lambda: link.ask(op="hello")["catalog"]["vss"] > 0)
    air = "Vehicle.Cabin.HVAC.AmbientAirTemperature"
    r = link.ask(op="vss", values={air: 21.5, "Vehicle.Speed": 50}, term_ms=1000)
    assert list(r["accepted"]) == [air] and list(r["rejected"]) == ["Vehicle.Speed"] and list(r["vss"]) == [air], r
    print("PASS one signal that is refused costs no other, and is not kept:", r["rejected"]["Vehicle.Speed"])


def token(folder):
    """A key of this run alone, and a token that may provide one signal."""
    def ssl(*a, data=None):
        return subprocess.run(["openssl", *a], input=data, check=True, capture_output=True).stdout

    def text(b):
        return base64.urlsafe_b64encode(b).rstrip(b"=")

    ssl("genrsa", "-out", f"{folder}/key", "2048")
    ssl("rsa", "-in", f"{folder}/key", "-pubout", "-out", f"{folder}/key.pub")
    claims = {"sub": "test", "iss": "test", "aud": ["kuksa.val"], "iat": 1700000000, "exp": 4000000000,
              "scope": "read provide:Vehicle.Cabin.HVAC.AmbientAirTemperature"}
    body = text(b'{"typ":"JWT","alg":"RS256"}') + b"." + text(json.dumps(claims).encode())
    Path(folder, "token").write_bytes(body + b"." + text(ssl("dgst", "-sha256", "-sign", f"{folder}/key", data=body)))


def run(link, broker_port):
    assert wait(lambda: link.ask(op="hello")["catalog"]["vss"] > 0)
    stub = val_pb2_grpc.VALStub(grpc.insecure_channel(f"127.0.0.1:{broker_port}"))
    paths = [AT + "Latitude", AT + "Longitude", "Vehicle.Speed"]
    met, torn = [], []

    def listen():
        try:
            for r in stub.Subscribe(val_pb2.SubscribeRequest(signal_paths=paths)):
                v = {p: d.value for p, d in r.entries.items()}
                if len(v) != 3:
                    torn.append(sorted(v))
                elif v[paths[0]].double != v[paths[1]].double or v[paths[0]].double != v[paths[2]].float:
                    torn.append([v[paths[0]].double, v[paths[1]].double, v[paths[2]].float])
                else:
                    met.append(v[paths[0]].double)
        except grpc.RpcError:
            pass

    threading.Thread(target=listen, daemon=True).start()
    time.sleep(0.5)
    met.clear(), torn.clear()
    for n in range(1, 61):
        r = link.ask(op="vss", values={p: n for p in paths}, term_ms=1000)
        assert len(r["accepted"]) == 3, r
        time.sleep(0.025)
    assert wait(lambda: 60.0 in met) and set(met) >= set(map(float, range(1, 61))) and not torn, (len(met), torn[:5])
    print(f"PASS 60 samples of three signals, {len(met)} messages, none with half of one")

    def times(ps):
        r = stub.GetValues(val_pb2.GetValuesRequest(signal_ids=[types_pb2.SignalID(path=p) for p in ps]))
        return [(d.timestamp.seconds, d.timestamp.nanos) for d in r.data_points]

    link.ask(op="vss", values={"Vehicle.Cabin.HVAC.AmbientAirTemperature": 21.5})
    begin = time.monotonic()
    link.ask(op="vss", values={p: 5 for p in paths}, term_ms=1000)
    while time.monotonic() - begin < 2.5:  # set again and again: it outlives its term
        link.ask(op="vss", values={p: 5 for p in paths}, term_ms=1000)
        time.sleep(0.3)
    assert all(p in link.ask(op="get")["vss"] for p in paths)
    assert wait(lambda: not any(p in link.ask(op="get")["vss"] for p in paths), 2)
    a, c = times(paths), times(["Vehicle.Cabin.HVAC.AmbientAirTemperature"])
    assert wait(lambda: times(["Vehicle.Cabin.HVAC.AmbientAirTemperature"]) != c, REPEAT + 1) and times(paths) == a
    print("PASS a value with a term is released when nobody sets it again; one without stays")

    link.ask(op="vss", values={paths[2]: 7}, term_ms=300)
    link.ask(op="vss", values={paths[2]: 8})
    time.sleep(0.8)
    assert link.ask(op="get")["vss"][paths[2]] == 8
    link.ask(op="vss", values={paths[2]: 9}, term_ms=300)
    link.ask(op="feed", on=False)
    time.sleep(0.8)
    assert paths[2] not in link.ask(op="get")["vss"]
    link.ask(op="feed", on=True)
    print("PASS set without a term it stays; a term ends also while the feed is off")

    r = link.ask(op="vss", values={paths[0]: None, paths[1]: 1.25, "Vehicle.No": 1, AT + "GNSSReceiver.FixType": "WELL"}, term_ms=1000)
    d = stub.GetValues(val_pb2.GetValuesRequest(signal_ids=[types_pb2.SignalID(path=p) for p in paths[:2]])).data_points
    assert not d[0].HasField("value") and d[1].value.double == 1.25, d
    assert r["unknown"] == ["Vehicle.No"] and list(r["rejected"]) == [AT + "GNSSReceiver.FixType"], r
    print("PASS 'no value', an unknown signal and a word that is not allowed, beside one that is taken")


def moves(link, broker_port):
    """An HMI's requests, as v2 brings them to a provider: a window goes its way, and its switch is back when it is there."""
    start = json.loads(START.read_text())
    assert wait(lambda: set(start) <= set(link.ask(op="get")["vss"])), set(start) - set(link.ask(op="get")["vss"])
    assert wait(lambda: link.ask(op="get")["actuators"]["claimed"] > 0)
    print(f"PASS all {len(start)} start values are taken by the catalogue")
    stub = val_pb2_grpc.VALStub(grpc.insecure_channel(f"127.0.0.1:{broker_port}"))
    window = "Vehicle.Cabin.Door.Row1.DriverSide.Window."
    paths = [window + n for n in ("Position", "Switch", "IsOpen")]

    def ask(path, **value):
        stub.Actuate(val_pb2.ActuateRequest(signal_id=types_pb2.SignalID(path=path), value=types_pb2.Value(**value)))

    def now():
        r = stub.GetValues(val_pb2.GetValuesRequest(signal_ids=[types_pb2.SignalID(path=p) for p in paths]))
        return r.data_points[0].value.uint32, r.data_points[1].value.string, r.data_points[2].value.bool
    assert now() == (0, "INACTIVE", False), now()
    begin = time.monotonic()
    ask(paths[1], string="ONE_SHOT_OPEN")
    assert wait(lambda: 10 < now()[0] < 90 and now()[1:] == ("ONE_SHOT_OPEN", True)), now()
    assert wait(lambda: now() == (100, "INACTIVE", True)), now()
    assert 3 < time.monotonic() - begin < 6
    ask(paths[1], string="ONE_SHOT_CLOSE")
    assert wait(lambda: 20 < now()[0] < 80), now()
    ask(paths[1], string="INACTIVE")
    time.sleep(0.5)
    at = now()
    time.sleep(1)
    assert now() == at and 0 < at[0] < 100 and at[1:] == ("INACTIVE", True), (at, now())
    link.ask(op="vss", values={paths[0]: None})
    ask(paths[1], string="ONE_SHOT_CLOSE")
    time.sleep(1)
    lost = stub.GetValues(val_pb2.GetValuesRequest(signal_ids=[types_pb2.SignalID(path=p) for p in paths])).data_points
    assert [p.HasField("value") for p in lost] == [False, True, False] and now()[1] == "INACTIVE", lost   # nor does it know whether it is open
    print("PASS a window moves in its time, stops midway, and does not move when its place is lost")
    for at, opened in ((50, True), (0, False)):
        r = link.ask(op="vss", values={paths[0]: at})
        assert r["follows"] == {paths[2]: opened} and now() == (at, "INACTIVE", opened), (r, now())
    link.ask(op="vss", values={paths[0]: 30}, term_ms=300)
    assert wait(lambda: not {paths[0], paths[2]} & set(link.ask(op="get")["vss"]), 2), "one of the two outlives its term"
    link.ask(op="vss", values={paths[0]: 30, paths[2]: False})
    assert now() == (30, "INACTIVE", False), now()                       # who says both is believed
    link.ask(op="release", paths=[paths[0]])
    assert not {paths[0], paths[2]} & set(link.ask(op="get")["vss"])
    print("PASS a window is open or shut as its place says, goes with it, and who says both is believed")
    fan = "Vehicle.Cabin.HVAC.Station.Row1.Driver.FanSpeed"
    ask(fan, uint32=60)
    assert wait(lambda: link.ask(op="get")["vss"][fan] == 60)
    print("PASS what does not move is so at once")


def rests(link, broker_port):
    """A parked car in calm weather, each of it to be set by a test; and it never says that it stands while its speed says otherwise."""
    speed, moving = "Vehicle.Speed", "Vehicle.IsMoving"
    other = {"Vehicle.ADAS.ABS.IsEngaged": (False, True), "Vehicle.ADAS.EBA.IsEngaged": (False, True), "Vehicle.ADAS.ESC.IsEngaged": (False, True),
             "Vehicle.Body.Raindetection.Intensity": (0, 60), "Vehicle.Body.Windshield.Front.Wiping.Mode": ("OFF", "FAST"),
             "Vehicle.Exterior.AirTemperature": (12, 31), "Vehicle.Exterior.Humidity": (55, 90), moving: (False, True),
             "Vehicle.Cabin.Door.Row2.DriverSide.IsChildLockActive": (False, True), "Vehicle.Cabin.Door.Row2.PassengerSide.IsChildLockActive": (False, True)}
    stub = val_pb2_grpc.VALStub(grpc.insecure_channel(f"127.0.0.1:{broker_port}"))

    def said(*paths):
        points = stub.GetValues(val_pb2.GetValuesRequest(signal_ids=[types_pb2.SignalID(path=p) for p in paths])).data_points
        return [getattr(d.value, d.value.WhichOneof("typed_value")) if d.HasField("value") else None for d in points]

    def put(**more):
        return link.ask(op="vss", **more)

    assert wait(lambda: said(*other) == [v[0] for v in other.values()]), said(*other)
    assert said(speed) == [None], "nobody has set a speed"
    print(f"PASS at rest the Databroker has all {len(other)}, and no speed")
    for p, (rest, set_to) in other.items():
        r = put(values={p: set_to})
        assert list(r["accepted"]) == [p] and said(p) == [set_to], (p, r["rejected"], said(p))
        put(values={p: rest})
    assert said(*other) == [v[0] for v in other.values()], said(*other)
    print("PASS each of them can be set, and set back")

    heard = []

    def listen():
        try:
            for r in stub.Subscribe(val_pb2.SubscribeRequest(signal_paths=[speed, moving])):
                heard.append({p: getattr(d.value, d.value.WhichOneof("typed_value") or "bool", None) for p, d in r.entries.items() if d.HasField("value")})
        except grpc.RpcError:
            pass

    threading.Thread(target=listen, daemon=True).start()
    assert wait(lambda: heard), "nothing heard"
    heard.clear()
    r = put(values={speed: 50})
    assert list(r["accepted"]) == [speed] and r["follows"] == {moving: True} and said(speed, moving) == [50, True], r
    r = put(values={moving: False})
    assert moving in r["rejected"] and said(moving) == [True], r
    r = put(values={speed: 40, moving: False})
    assert list(r["accepted"]) == [speed] and moving in r["rejected"] and said(speed, moving) == [40, True], r
    time.sleep(REPEAT + 0.5)
    put(values={speed: 0})
    assert said(speed, moving) == [0, False]
    time.sleep(0.3)
    now = {}
    for h in heard:
        now.update(h)
        assert speed not in now or not now[speed] or now.get(moving), ("it stands at a speed", heard)
    print(f"PASS it moves and stands as its speed says, in the same message: {len(heard)} heard, none with a speed and standing")
    put(values={speed: 30}, term_ms=300)
    assert wait(lambda: not {speed, moving} & set(link.ask(op="get")["vss"]), 2), "one of the two outlives its term"
    put(values={moving: False})
    put(values={speed: 30})
    link.ask(op="release", paths=[speed])
    assert not {speed, moving} & set(link.ask(op="get")["vss"])
    print("PASS where nobody says the speed any more, nobody says that it moves")


def quiet(link, broker_port, broker):
    """A car that stands still: nothing between the repeats; what changes, at once; and all of it for who comes late."""
    start = json.loads(START.read_text())
    assert wait(lambda: set(start) <= set(link.ask(op="get")["vss"]))
    paths, got = sorted(start), []

    def listen():
        try:
            for r in stub().Subscribe(val_pb2.SubscribeRequest(signal_paths=paths)):
                got.append((time.monotonic(), set(r.entries)))
        except grpc.RpcError:
            pass

    def stub():
        return val_pb2_grpc.VALStub(grpc.insecure_channel(f"127.0.0.1:{broker_port}"))

    def there():
        try:
            points = stub().GetValues(val_pb2.GetValuesRequest(signal_ids=[types_pb2.SignalID(path=p) for p in paths])).data_points
            return len(points) == len(paths) and all(d.HasField("value") for d in points)
        except grpc.RpcError:
            return False

    assert wait(there, 1), "a client that comes late misses a value"
    threading.Thread(target=listen, daemon=True).start()
    assert wait(lambda: got, 2)
    time.sleep(0.3)
    got.clear()
    time.sleep(2 * REPEAT + 1)
    # What the car is (its brand, the driver's side) the Databroker keeps, and tells its readers only when it changes.
    fixed = {l["path"] for l in link.ask(op="catalog")["leaves"] if l["type"] == "attribute"}
    said = {p: sum(p in s for _, s in got) for p in paths if p not in fixed}
    assert set(said.values()) <= {2, 3}, (len(got), {p: n for p, n in said.items() if n not in (2, 3)})
    print(f"PASS standing still, each of {len(said)} values is said {min(said.values())} to {max(said.values())} times in {2 * REPEAT + 1} s")

    air = "Vehicle.Cabin.HVAC.AmbientAirTemperature"
    late = []
    for n in range(20):
        got.clear()
        begin = time.monotonic()
        link.ask(op="vss", values={air: 15 + n / 2})
        assert wait(lambda: any(air in s for _, s in got), 1), "a change is not told"
        late.append(next(t for t, s in got if air in s) - begin)
        time.sleep(0.03)
    assert max(late) < 0.1, max(late)
    print(f"PASS a change is told at once: 20 of them, the slowest after {max(late) * 1000:.0f} ms")

    link.ask(op="feed", on=False)
    time.sleep(0.4)
    got.clear()
    time.sleep(REPEAT + 0.5)
    assert not got, "the feed is off and something is said"
    link.ask(op="feed", on=True)
    assert wait(lambda: set(said) <= set().union(*[s for _, s in got]), 1)
    print("PASS nothing while the feed is off, and all of it within a second when it is on again")

    broker("again")
    assert wait(there, REPEAT + 5), "a new Databroker does not get the values"
    print("PASS a Databroker that was started anew has all values")


def between(what, guard, token, *more):
    broker_port, port = free(), free()
    children = []

    def broker(again=""):
        if again:
            children[0].kill()
            children[0].wait()
        child = subprocess.Popen([BROKER, "--address", "127.0.0.1", "--port", str(broker_port), "--vss", VSS, "--insecure", *guard],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        children[:1] = [child]
    try:
        broker()
        children.append(subprocess.Popen([GATEWAY, "--port", "", "--listen", f"127.0.0.1:{port}", "--broker", f"127.0.0.1:{broker_port}",
                                          "--ca", "", "--dbc", "", "--token", token, *(more or ["--no-actuators"])]))
        what(Link(port), broker_port, *([broker] if what is quiet else []))
    finally:
        for c in children:
            c.kill()


between(run, ["--disable-authorization"], "/dev/null")
between(moves, ["--disable-authorization"], "/dev/null", "--start", str(START))
between(rests, ["--disable-authorization"], "/dev/null", "--start", str(START))
between(quiet, ["--disable-authorization"], "/dev/null", "--start", str(START), "--no-actuators")
with tempfile.TemporaryDirectory() as folder:
    token(folder)
    between(refused, ["--jwt-public-key", f"{folder}/key.pub"], f"{folder}/token")
