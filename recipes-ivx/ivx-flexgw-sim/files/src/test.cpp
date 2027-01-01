// SPDX-License-Identifier: MIT
// The parts that need no Databroker: value checks and the CAN frames.
#include <sys/stat.h>
#include <unistd.h>

#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <sstream>

#include "can_route.h"
#include "follows.h"
#include "moving.h"
#include "probe.h"
#include "values.h"

static int failures = 0;
static void is(const std::string& what, const std::string& got, const std::string& wanted) {
    if (got == wanted) return;
    printf("FAIL %s: %s, not %s\n", what.c_str(), got.c_str(), wanted.c_str());
    failures++;
}

static std::string as(const std::string& type, const Json::Value& v, Json::Value min = {}, Json::Value max = {}, Json::Value allowed = {}) {
    Leaf leaf;
    leaf.datatype = type;
    leaf.min = min, leaf.max = max, leaf.allowed = allowed;
    try {
        bool clamped;
        std::string out = dump(coerce(leaf, v, clamped));
        return clamped ? out + " clamped" : out;
    } catch (const Reject&) {
        return "rejected";
    }
}

static std::string bytes(const DbcMessage& m, const std::map<std::string, double>& values) {
    std::string out;
    for (auto b : encode(m, values)) {
        char h[3];
        snprintf(h, sizeof h, "%02x", b);
        out += h;
    }
    return out;
}

// A window, a roof that can tilt, and a seat.
static void moving() {
    Moving::Leaves car;
    const auto leaf = [&](const std::string& path, const std::string& unit = "", const char* last = nullptr) {
        car[path].unit = unit;
        if (!last) return;
        for (const char* w : {"INACTIVE", "CLOSE", "OPEN", "ONE_SHOT_CLOSE", "ONE_SHOT_OPEN", last}) car[path].allowed.append(w);
    };
    const std::string w = "Vehicle.W.", r = "Vehicle.R.", s = "Vehicle.Cabin.Seat.Row1.DriverSide.Position";
    leaf(w + "Switch", "", "OPEN"), leaf(w + "Position", "percent"), leaf(w + "IsOpen"), leaf(w + "IsLocked");
    leaf(r + "Switch", "", "TILT_UP"), leaf(r + "Position", "percent"), leaf(s, "mm"), leaf("Vehicle.Lamp.Switch"), leaf("Vehicle.Lamp.Position");
    Json::Value now(Json::objectValue);
    now[w + "Position"] = 0;
    now[s] = 100;
    Moving m;
    is("not one that moves", m.asked(car, now, w + "IsLocked", true) || m.asked(car, now, "Vehicle.Lamp.Switch", "ON") || m.asked(car, now, "Vehicle.No", 1) ? "asked" : "", "");
    is("nothing moves", dump(m.go(1)), "{}");
    is("asked", m.asked(car, now, w + "Switch", "ONE_SHOT_OPEN") ? "yes" : "no", "yes");
    is("at once the switch", dump(m.go(0)), R"({"Vehicle.W.IsOpen":false,"Vehicle.W.Position":0,"Vehicle.W.Switch":"ONE_SHOT_OPEN"})");
    is("on its way", dump(m.go(1)), R"({"Vehicle.W.IsOpen":true,"Vehicle.W.Position":25,"Vehicle.W.Switch":"ONE_SHOT_OPEN"})");
    m.asked(car, now, w + "Switch", "INACTIVE");
    is("stopped", dump(m.go(9)), R"({"Vehicle.W.IsOpen":true,"Vehicle.W.Position":25,"Vehicle.W.Switch":"INACTIVE"})");
    is("and stays", dump(m.go(9)), "{}");
    now[w + "Position"] = 25;
    m.asked(car, now, w + "Switch", "ONE_SHOT_CLOSE");
    is("shut, and the switch is back", dump(m.go(9)), R"({"Vehicle.W.IsOpen":false,"Vehicle.W.Position":0,"Vehicle.W.Switch":"INACTIVE"})");
    m.asked(car, now, w + "Switch", "OPEN");
    is("held to the end", m.go(9)[w + "Switch"].asString(), "OPEN");
    m.asked(car, now, w + "Position", 50);
    is("to a place", dump(m.go(9)), R"({"Vehicle.W.IsOpen":true,"Vehicle.W.Position":50,"Vehicle.W.Switch":"INACTIVE"})");
    m.asked(car, now, r + "Switch", "TILT_UP");
    is("tilted", dump(m.go(2)), R"({"Vehicle.R.Position":-50,"Vehicle.R.Switch":"TILT_UP"})");
    m.said(r + "Position");
    is("somebody else says where it is", dump(m.go(2)), "{}");
    m.asked(car, now, s, 200);
    for (const char* at : {"150", "200"}) is("a seat", dump(m.go(1)), "{\"" + s + "\":" + at + "}");
    is("a seat there", dump(m.go(1)), "{}");
    now[w + "Position"] = Json::Value(), now.removeMember(s);
    is("lost: it does not move", (m.asked(car, now, w + "Switch", "ONE_SHOT_OPEN") ? "asked " : "") + dump(m.go(1)), "asked {}");
    is("a seat that nobody has placed", m.asked(car, now, s, 5) ? "moves" : "echo", "echo");
}

// Whether the car moves, by its speed. In both, "-" is nobody's word and "null" a lost signal.
static std::string moves(const char* speed, const char* set, const char* was_speed = "-", const char* was = "-") {
    const auto put = [](Json::Value& v, const char* path, const std::string& word) {
        if (word == "-") return;
        v[path] = word == "null" ? Json::Value() : word == "true" || word == "false" ? Json::Value(word == "true") : Json::Value(std::stod(word));
    };
    Json::Value values(Json::objectValue), now(Json::objectValue);
    put(values, SPEED, speed), put(values, MOVING, set), put(now, SPEED, was_speed), put(now, MOVING, was);
    std::string refused;
    const Json::Value more = follows(values, now, refused);
    for (const auto& p : more.getMemberNames()) values[p] = more[p];
    return (values.isMember(MOVING) ? dump(values[MOVING]) : "-") + (refused.empty() ? "" : " refused");
}

static void following() {
    is("drives", moves("50", "-", "-", "false"), "true");
    is("backwards", moves("-3", "-"), "true");
    is("stops", moves("0", "-", "50", "true"), "false");
    is("stands, says the speed", moves("0", "false", "50", "true"), "false");
    is("standing at 50", moves("50", "false"), "true refused");
    is("standing, and it was at 50", moves("-", "false", "50", "true"), "- refused");
    is("standing, and it was at 50 with the signal lost", moves("-", "false", "50", "null"), "true refused");
    is("a drive begins at 0", moves("0", "true"), "true");
    is("no speed: as it is set", moves("-", "false") + moves("-", "true"), "falsetrue");
    is("another signal", moves("-", "-", "50", "true"), "-");
    is("the speed is lost", moves("null", "-", "50", "true"), "null");
    is("and is back", moves("30", "-", "null", "null"), "true");
    is("lost by hand while it drives", moves("-", "null", "50", "true"), "null");
    is("and stays lost", moves("60", "-", "50", "null"), "-");
    is("lost by hand before there is a speed", moves("60", "-", "-", "null"), "-");
}

// ---- the probe: what a laptop may set, the route's line, the made-up car

static std::string may(const std::string& path, const Json::Value& v) {
    Json::Value values(Json::objectValue), refused(Json::objectValue);
    values[path] = v;
    const Json::Value out = probe::allowed(values, refused);
    if (out.isMember(path) == refused.isMember(path)) return "both or neither";
    return out.isMember(path) ? "yes" : "no";
}

static std::string said(const std::string& file) {
    std::ostringstream text;
    text << std::ifstream(file).rdbuf();
    return text.str();
}

template <class F> static std::string thrown(F f) {
    try { f(); } catch (const std::exception& e) { return e.what(); }
    return "";
}

static void a_probe() {
    for (const auto& path : probe::reads()) {
        is(path + " is no place", probe::is_place(path) ? "a place" : "", "");
        is(path + ", lost", may(path, Json::Value()), "yes");
    }
    is("reads", std::to_string(probe::reads().size()), "23");
    is("fix is read", probe::is_place("Vehicle.CurrentLocation.GNSSReceiver.FixType") ? "a place" : "", "");
    is("where it stands stays, and when it was measured does not", probe::stays("Vehicle.CurrentLocation.Latitude") && !probe::stays("Vehicle.CurrentLocation.Timestamp") && !probe::stays("Vehicle.Speed") ? "" : "no", "");
    is("latitude is a place", probe::is_place("Vehicle.CurrentLocation.Latitude") ? "a place" : "", "a place");
    for (const char* path : {"Vehicle.Driver.Identifier.Subject", "Vehicle.Cabin.Door.Row1.DriverSide.IsLocked", "Vehicle", "", "Vehicle.Speed ",
                             "Vehicle.Cabin.HVAC.Station.Row1.Driver.Temperature"})
        is(std::string("not its: ") + path, may(path, 1), "no");
    is("speed", may("Vehicle.Speed", 130.5) + may("Vehicle.Speed", 0) + may("Vehicle.Speed", 250), "yesyesyes");
    is("no speed", may("Vehicle.Speed", 250.1) + may("Vehicle.Speed", -1) + may("Vehicle.Speed", "50") + may("Vehicle.Speed", true) +
                       may("Vehicle.Speed", std::numeric_limits<double>::quiet_NaN()) + may("Vehicle.Speed", Json::Value(Json::arrayValue)), "nononononono");
    is("a door", may("Vehicle.Body.Hood.IsOpen", true) + may("Vehicle.Body.Hood.IsOpen", 1) + may("Vehicle.Body.Hood.IsOpen", "true"), "yesnono");
    is("the wiper", may("Vehicle.Body.Windshield.Front.Wiping.Mode", "FAST") + may("Vehicle.Body.Windshield.Front.Wiping.Mode", "fast"), "yesno");
    is("the time", may("Vehicle.CurrentLocation.Timestamp", "2027-01-01T12:00:00.000Z") + may("Vehicle.CurrentLocation.Timestamp", "now") +
                       may("Vehicle.CurrentLocation.Timestamp", std::string(99, '1')), "yesnono");

    int points = 0;
    // Of three made-up points, encoded by the dashboard's own code: the whole line, and the same in two parts that share the middle one.
    const std::string whole = "gejAnwiFohCzm@o~C|vI", first = "gejAnwiFohCzm@", second = "wnnAjfkFo~C|vI";
    auto joined = [&](const std::vector<std::string>& parts) { const std::string line = probe::join(parts, points); return line + " " + std::to_string(points); };
    is("a line of one part", joined({whole}), whole + " 3");
    is("a line of two parts", joined({first, second}), whole + " 3");
    is("no part", joined({}), " 0");
    is("no line", thrown([&] { probe::join({"_izl"}, points); }), "the route's line is not understood");
    is("no such letter", thrown([&] { probe::join({"\x01\x02"}, points); }), "the route's line is not understood");

    char folder[] = "/tmp/probe-XXXXXX";
    if (!mkdtemp(folder)) return is("a folder", "", "one");
    const std::string at = folder, file = at + "/car";
    const probe::Car car(file, at);
    const std::string none = "no vehicle's stand-in runs here: the car's state is its own";
    std::ofstream(file) << "area 1 2\ncar parked\n";
    is("no stand-in runs", thrown([&] { car.set("driving"); }), none);
    is("and nothing is written", said(file), "area 1 2\ncar parked\n");
    mkdir((at + "/17").c_str(), 0700);
    std::ofstream(at + "/17/comm") << "vehicle-standin\n";
    is("parked", car.now(), "parked");
    car.set("driving");
    is("longer", said(file), "area 1 2\ncar driving\n");
    car.set("ready");
    is("shorter, and no rest", said(file), "area 1 2\ncar ready\n");
    is("another word", thrown([&] { car.set("driving; reboot"); }), "car is parked, ready or driving");
    remove(file.c_str());
    is("a real car has no such file", thrown([&] { car.set("driving"); }), none);
    is("another program", probe::runs("ivx-flexgw-sim", at) ? "runs" : "no", "no");
    remove((at + "/17/comm").c_str()), rmdir((at + "/17").c_str()), rmdir(folder);
}

// A window's place says whether it is open.
void a_window() {
    const std::string one = "Vehicle.Cabin.Door.Row2.DriverSide.Window.", at = one + "Position", open = one + "IsOpen";
    auto json = [](const char* text) { Json::Value v; std::istringstream(text) >> v; return v; };
    auto says = [&](const char* set, const char* now) { return dump(windows(json(set), json(now))).substr(0, 200); };
    const std::string P = "\"" + at + "\":", O = "\"" + open + "\":";
    auto with = [&](const std::string& set, const std::string& now) { return says(("{" + set + "}").c_str(), ("{" + now + "}").c_str()); };
    is("a window half down is open", with(P + "50", P + "0," + O + "false"), "{" + O + "true}");
    is("shut, it is shut", with(P + "0", P + "50," + O + "true"), "{" + O + "false}");
    is("its place lost, nobody knows", with(P + "null", P + "50," + O + "true"), "{" + O + "null}");
    is("who says it, says it", with(P + "50," + O + "false", ""), "{}");
    is("lost by hand it stays lost", with(P + "50", P + "0," + O + "null"), "{}");
    is("found again with its place", with(P + "50", P + "null," + O + "null"), "{" + O + "true}");
    is("the roof is no window", with("\"Vehicle.Cabin.Sunroof.Position\":50", ""), "{}");
    is("it follows its own place", followed(open), at);
    is("a place follows nothing", followed(at), "");
}

int main() {
    moving();
    following();
    a_window();
    Json::Value fuels(Json::arrayValue);
    fuels.append("E85");
    fuels.append("GASOLINE");
    is("bool", as("boolean", "On"), "true");
    is("bool 0", as("boolean", 0), "false");
    is("bool 2", as("boolean", 2), "rejected");
    is("uint8", as("uint8", 150, Json::Value(), 100u), "100 clamped");
    is("uint8 low", as("uint8", -1), "0 clamped");
    is("uint8 high", as("uint8", 300), "255 clamped");
    is("uint8 text", as("uint8", "7"), "7");
    is("uint8 word", as("uint8", "x"), "rejected");
    is("int8 half", as("int8", 2.5), "2 clamped");
    is("int64", as("int64", Json::Int64(9007199254740993)), "9007199254740993");
    is("int64 min", as("int64", -1e30), "-9223372036854775808 clamped");
    is("uint64 max", as("uint64", 1e30), "18446744073709551615 clamped");
    is("float", as("float", 42.5), "42.5");
    is("float max", as("float", 99, Json::Value(), 50), "50.0 clamped");
    is("string", as("string", 5), "\"5\"");
    is("allowed", as("string", "E85", {}, {}, fuels), "\"E85\"");
    is("not allowed", as("string", "WATER", {}, {}, fuels), "rejected");
    is("list", as("string[]", "E85, GASOLINE", {}, {}, fuels), "[\"E85\",\"GASOLINE\"]");
    is("list not allowed", as("string[]", "E85,WATER", {}, {}, fuels), "rejected");
    is("numbers", as("uint8[]", "1,2"), "[1,2]");
    is("json", as("uint8[]", "[1,2]"), "[1,2]");
    is("not a list", as("uint8[]", 5), "rejected");
    is("no value", as("float", Json::Value(), 1, 50), "null");
    is("no value, list", as("string[]", Json::Value(), {}, {}, fuels), "null");
    is("timestamp", as("timestamp", 5), "rejected");

    auto m = parse_dbc("BO_ 3221225472 VECTOR__INDEPENDENT_SIG_MSG: 0 Vector__XXX\n SG_ None : 0|8@1+ (1,0) [0|0] \"\" X\n"
                       "BO_ 2147484009 M: 8 X\n"
                       " SG_ Intel : 4|12@1+ (0.5,0) [0|100] \"km/h\" X\n"
                       " SG_ Motorola : 23|16@0- (1,-10) [0|0] \"\" X\r\n"
                       "BA_ \"GenSigStartValue\" SG_ 2147484009 Intel 8;\n");
    is("messages", std::to_string(m.size()), "1");
    if (m.size() != 1 || m[0].signals.size() != 2) return 1;
    is("id", std::to_string(m[0].id) + (m[0].extended ? "x" : ""), "361x");
    is("initial", std::to_string(m[0].signals[0].initial), "4.000000");
    is("range", m[0].signals[1].max ? "yes" : "no", "no");
    is("frame", bytes(m[0], {{"Intel", 1000.0 / 16}, {"Motorola", -11}}), "d007ffff00000000");
    is("frame, too much", bytes(m[0], {{"Intel", 1e9}, {"Motorola", -10}}), "f0ff000000000000");
    a_probe();
    if (!failures) puts("ok");
    return failures != 0;
}
