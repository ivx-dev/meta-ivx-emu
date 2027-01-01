// SPDX-License-Identifier: MIT
#include "probe.h"

#include <dirent.h>
#include <fcntl.h>
#include <linux/tipc.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <fstream>
#include <map>
#include <sstream>
#include <stdexcept>

namespace probe {
namespace {
struct Limit {
    enum { Number, Bool, Words, Time } kind;
    double min = 0, max = 0;
    std::vector<std::string> words;
};

const std::string HERE = "Vehicle.CurrentLocation.", FIX = HERE + "GNSSReceiver.FixType";

const std::map<std::string, Limit>& limits() {
    static const std::map<std::string, Limit> all = [] {
        std::map<std::string, Limit> m;
        const Limit yes{Limit::Bool, 0, 0, {}}, percent{Limit::Number, 0, 100, {}};
        for (std::string door : {"Row1.DriverSide", "Row1.PassengerSide", "Row2.DriverSide", "Row2.PassengerSide"}) {
            m["Vehicle.Cabin.Door." + door + ".IsOpen"] = yes;
            m["Vehicle.Cabin.Door." + door + ".Window.Position"] = percent;
        }
        for (std::string one : {"Body.Trunk.Rear.IsOpen", "Body.Hood.IsOpen", "ADAS.ABS.IsEngaged", "ADAS.EBA.IsEngaged", "ADAS.ESC.IsEngaged",
                                "IsMoving", "Cabin.Seat.Row1.DriverSide.IsOccupied"})
            m["Vehicle." + one] = yes;
        m["Vehicle.Cabin.Sunroof.Position"] = percent;
        m["Vehicle.Cabin.HVAC.AmbientAirHumidity"] = percent;
        m["Vehicle.Body.Raindetection.Intensity"] = percent;
        m["Vehicle.Exterior.AirTemperature"] = {Limit::Number, -40, 55, {}};
        m["Vehicle.Cabin.HVAC.AmbientAirTemperature"] = {Limit::Number, -40, 80, {}};
        m["Vehicle.Speed"] = {Limit::Number, 0, 250, {}};
        m["Vehicle.Body.Windshield.Front.Wiping.Mode"] = {Limit::Words, 0, 0, {"OFF", "SLOW", "MEDIUM", "FAST", "INTERVAL", "RAIN_SENSOR"}};
        m[FIX] = {Limit::Words, 0, 0, {"NONE", "TWO_D", "TWO_D_SATELLITE_BASED_AUGMENTATION", "TWO_D_GROUND_BASED_AUGMENTATION",
                  "TWO_D_SATELLITE_AND_GROUND_BASED_AUGMENTATION", "THREE_D", "THREE_D_SATELLITE_BASED_AUGMENTATION",
                  "THREE_D_GROUND_BASED_AUGMENTATION", "THREE_D_SATELLITE_AND_GROUND_BASED_AUGMENTATION"}};
        m[HERE + "Latitude"] = {Limit::Number, -90, 90, {}};
        m[HERE + "Longitude"] = {Limit::Number, -180, 180, {}};
        m[HERE + "Heading"] = {Limit::Number, 0, 360, {}};
        m[HERE + "Altitude"] = {Limit::Number, -500, 9000, {}};
        m[HERE + "HorizontalAccuracy"] = m[HERE + "VerticalAccuracy"] = {Limit::Number, 0, 10000, {}};
        m[HERE + "Timestamp"] = {Limit::Time, 0, 0, {}};
        return m;
    }();
    return all;
}

// Why V is not within L; nothing: it is. No value in the words: it may be a place.
std::string outside(const Limit& l, const Json::Value& v) {
    if (v.isNull()) return "";
    switch (l.kind) {
        case Limit::Bool: return v.isBool() ? "" : "true or false is wanted";
        case Limit::Number:
            if (!v.isNumeric() || v.isBool()) return "a number is wanted";
            return v.asDouble() >= l.min && v.asDouble() <= l.max ? "" : "out of its range";  // not-a-number is neither
        case Limit::Words: return v.isString() && std::count(l.words.begin(), l.words.end(), v.asString()) ? "" : "none of its words";
        case Limit::Time: {
            const std::string t = v.isString() ? v.asString() : "";
            return t.size() >= 20 && t.size() <= 35 && t.find_first_not_of("0123456789-:.+TZ") == std::string::npos ? "" : "a time is wanted";
        }
    }
    return "not known";
}

// ---- Navigation, over TIPC: Theia's head of 24 bytes, then the message in protobuf's form

constexpr uint32_t NAVIGATION = 0xD0495301, ITS = 20;
constexpr size_t POINTS = 200000, LINE = 4 << 20;  // more is no road: refused

struct __attribute__((packed)) Head {
    uint8_t version, kind;
    uint16_t size;
    uint64_t at;
    uint16_t service, method;
    uint32_t number;
    uint16_t status;
    uint8_t rest[2];
};
static_assert(sizeof(Head) == 24);

uint16_t service(const std::string& name) {
    uint32_t h = 5381;
    for (unsigned char c : name) h = h * 33 + c;
    return h & 0xFFFF;
}

std::string varint(uint64_t n) {
    std::string out;
    for (; n > 127; n >>= 7) out += char((n & 127) | 128);
    return out + char(n);
}

struct Fields {
    std::map<uint32_t, uint64_t> numbers;
    std::map<uint32_t, std::string> texts;
};

Fields fields(const std::string& b) {
    Fields out;
    size_t i = 0;
    auto next = [&] {
        uint64_t v = 0;
        for (int s = 0; s < 64; s += 7) {
            if (i >= b.size()) break;
            const uint8_t c = b[i++];
            v |= uint64_t(c & 127) << s;
            if (c < 128) return v;
        }
        throw std::runtime_error("Navigation's answer is not understood");
    };
    auto skip = [&](uint64_t n) {
        if (n > b.size() - i) throw std::runtime_error("Navigation's answer is cut");
        i += n;
        return b.substr(i - n, n);
    };
    while (i < b.size()) {
        const uint64_t tag = next();
        const uint32_t field = tag >> 3;
        switch (tag & 7) {
            case 0: out.numbers[field] = next(); break;
            case 1: skip(8); break;
            case 2: { const uint64_t n = next(); out.texts[field] = skip(n); break; }
            case 5: skip(4); break;
            default: throw std::runtime_error("Navigation's answer is not understood");
        }
    }
    return out;
}

using Clock = std::chrono::steady_clock;

Fields ask(const std::string& what, const std::string& body, Clock::time_point until) {
    static uint32_t number = 0;
    ++number;
    const int fd = socket(AF_TIPC, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (fd < 0) throw std::runtime_error("no TIPC on this unit");
    struct Shut { int fd; ~Shut() { close(fd); } } shut{fd};
    auto wait = [&] {
        const auto left = std::chrono::duration_cast<std::chrono::microseconds>(until - Clock::now()).count();
        if (left <= 0) throw std::runtime_error("Navigation does not answer");
        timeval t{time_t(left / 1000000), suseconds_t(left % 1000000)};
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &t, sizeof t);
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &t, sizeof t);
    };
    wait();
    sockaddr_tipc to{};
    to.family = AF_TIPC;
    to.addrtype = TIPC_ADDR_NAME;
    to.scope = TIPC_NODE_SCOPE;  // this unit's own Navigation
    to.addr.name.name = {NAVIGATION, ITS};
    Head head{2, 0x21, uint16_t(body.size()), uint64_t(std::chrono::system_clock::now().time_since_epoch().count()),
              service("system_navigation_" + what), 0, number, 0, {0, 0}};
    const std::string message = std::string(reinterpret_cast<char*>(&head), sizeof head) + body;
    if (connect(fd, reinterpret_cast<sockaddr*>(&to), sizeof to) || send(fd, message.data(), message.size(), MSG_NOSIGNAL) != ssize_t(message.size()))
        throw std::runtime_error("Navigation does not answer");
    for (std::vector<char> got(66000);;) {
        wait();
        const ssize_t n = recv(fd, got.data(), got.size(), 0);
        if (n < ssize_t(sizeof head)) throw std::runtime_error("Navigation does not answer");
        memcpy(&head, got.data(), sizeof head);
        if (head.kind != 0x22 || head.number != number) continue;
        if (head.size > n - sizeof head) throw std::runtime_error("Navigation's answer is cut");
        return fields(std::string(got.data() + sizeof head, head.size));
    }
}

// ---- encoded polylines

std::vector<std::pair<int64_t, int64_t>> points_of(const std::string& line) {
    std::vector<std::pair<int64_t, int64_t>> out;
    int64_t at[2] = {0, 0};
    for (size_t i = 0; i < line.size();) {
        for (auto& one : at) {
            int64_t v = 0;
            for (int s = 0;; s += 5) {
                const int c = i < line.size() ? (unsigned char)line[i++] - 63 : -1;
                if (c < 0 || c > 63 || s > 35) throw std::runtime_error("the route's line is not understood");
                v |= int64_t(c & 31) << s;
                if (c < 32) break;
            }
            one += v & 1 ? ~(v >> 1) : v >> 1;
        }
        out.emplace_back(at[0], at[1]);
    }
    return out;
}

void put(std::string& line, int64_t d) {
    uint64_t v = d < 0 ? ~(uint64_t(d) << 1) : uint64_t(d) << 1;
    for (; v >= 32; v >>= 5) line += char((32 | (v & 31)) + 63);
    line += char(v + 63);
}
}  // namespace

bool stays(const std::string& path) { return is_place(path) && path != HERE + "Timestamp"; }

bool is_place(const std::string& path) { return path.compare(0, HERE.size(), HERE) == 0 && path != FIX; }

const std::vector<std::string>& reads() {
    static const std::vector<std::string> all = [] {
        std::vector<std::string> out;
        for (const auto& [path, limit] : limits())
            if (!is_place(path)) out.push_back(path);
        return out;
    }();
    return all;
}

Json::Value allowed(const Json::Value& values, Json::Value& refused) {
    Json::Value out(Json::objectValue);
    for (const auto& path : values.getMemberNames()) {
        const auto limit = limits().find(path);
        const std::string why = limit == limits().end() ? "not the dashboard's to set" : outside(limit->second, values[path]);
        if (why.empty()) out[path] = values[path];
        else refused[path] = why;
    }
    return out;
}

std::string join(const std::vector<std::string>& parts, int& points) {
    std::string line;
    std::pair<int64_t, int64_t> last{0, 0};
    points = 0;
    for (const auto& part : parts)
        for (const auto& p : points_of(part)) {
            if (points && p == last) continue;  // a part begins where the one before it ended
            put(line, p.first - last.first);
            put(line, p.second - last.second);
            last = p;
            ++points;
        }
    return line;
}

Json::Value route() {
    Json::Value out;
    const auto until = Clock::now() + std::chrono::milliseconds(1500);  // the values' term is 3 s: they are not to end meanwhile
    Fields now = ask("NavigationNow", "", until);
    uint64_t number = 0;
    if (now.texts.count(33)) number = fields(now.texts[33]).numbers[1];  // the one offered on the screen
    if (!number) number = now.numbers[10];                              // or the one on the way
    out["planned"] = number != 0;
    if (!number) return out;
    std::vector<std::string> parts;
    size_t size = 0;
    for (uint64_t at = 0, all = 1; at < all;) {
        Fields part = ask("NavRouteAsk", "\x08" + varint(number) + "\x10" + varint(at), until);
        all = part.numbers[2];
        const uint64_t count = part.numbers[3];
        if (!at && !count) {  // a destination is chosen, and its route not there yet: Navigation still works, or waits for the car's position
            out["planned"] = false;
            return out;
        }
        if (part.numbers[1] > 1 || !count || all > POINTS || (size += part.texts[4].size()) > LINE)
            throw std::runtime_error("the route changed while it was read: ask again");
        at += count;
        parts.push_back(part.texts[4]);
    }
    int points = 0;
    out["polyline"] = join(parts, points);
    out["points"] = points;
    out["digits"] = 6;
    out["number"] = Json::UInt64(number);
    return out;
}

// ---- the made-up car

bool runs(const std::string& name, const std::string& proc) {
    DIR* d = opendir(proc.c_str());
    if (!d) return false;
    bool found = false;
    while (const dirent* e = readdir(d)) {
        if (found || !isdigit((unsigned char)e->d_name[0])) continue;
        std::string is;
        std::getline(std::ifstream(proc + "/" + e->d_name + "/comm") >> std::ws, is);
        found = is == name.substr(0, 15);
    }
    closedir(d);
    return found;
}

std::string Car::text() const {
    std::ifstream in(file_);
    if (!in || !runs("vehicle-standin", proc_)) throw std::runtime_error("no vehicle's stand-in runs here: the car's state is its own");
    std::ostringstream text;
    text << in.rdbuf();
    return text.str();
}

std::string Car::now() const {
    std::istringstream lines(text());
    for (std::string line; std::getline(lines, line);)
        if (line.compare(0, 4, "car ") == 0) return line.substr(4);
    throw std::runtime_error("the stand-in's file does not say how the car is");
}

void Car::set(const std::string& word) const {
    if (word != "parked" && word != "ready" && word != "driving") throw std::runtime_error("car is parked, ready or driving");
    std::istringstream lines(text());
    std::string out;
    bool said = false;
    for (std::string line; std::getline(lines, line);) {
        const bool its = line.compare(0, 4, "car ") == 0;
        said |= its;
        out += (its ? "car " + word : line) + "\n";
    }
    if (!said) throw std::runtime_error("the stand-in's file does not say how the car is");
    // In place: the folder is root's, and this is not root. In one write, and only then the rest is cut off.
    const int fd = open(file_.c_str(), O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    const bool ok = fd >= 0 && pwrite(fd, out.data(), out.size(), 0) == ssize_t(out.size()) && ftruncate(fd, out.size()) == 0;
    const int error = errno;
    if (fd >= 0) close(fd);
    if (!ok) throw std::runtime_error(std::string("the stand-in's file: ") + strerror(error));
}
}  // namespace probe
