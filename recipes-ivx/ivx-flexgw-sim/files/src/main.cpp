// SPDX-License-Identifier: MIT
// ivx-flexgw-sim: the FlexRay gateway's stand-in, feeding the KUKSA ingestion.
//
// In the car the FlexRay gateway hands the vehicle's signals to the signal mapper, and the
// mapper puts them into the KUKSA Databroker as VSS (IVX-VEH). The mapper is the only part
// that changes from one platform to the next; above it every platform speaks VSS. So the
// emulator injects at that seam: this daemon takes signal values addressed by VSS path
// (from the emulator's control service: the extended-controls panel, the console, the
// tests) and publishes them into the Databroker the way a provider does. The whole VSS
// catalog the Databroker serves can be set, not only what one mapper happens to map.
//
// It is also the vehicle for the actuators nobody else provides: it claims them (KUKSA v2
// provider stream) and watches the targets written through the v1 API (which AGL's apps
// use; read-only, AGL's own v1 services still get them), reports every actuation request
// the HMI makes, and with echo on the vehicle follows the request (the current value
// becomes the requested one), as the Android Emulator's VHAL echoes a property set. What moves
// in a car (windows, roof, shades, doors, trunk, hood, seats) takes its time (moving.h).
//
//     control service --virtio-serial org.ivx.flexgw.0 (or TCP, --listen)--> ivx-flexgw-sim
//         --KUKSA v2 PublishValue / OpenProviderStream--> Databroker (VSS)
//         --optional: SocketCAN, the frames of a DBC--> a CAN mapper (kuksa-can-provider)
//
// The CAN route stays for testing a CAN-based mapper (AGL's sample DBC on can0); it is off
// when the platform has no DBC or no CAN interface.
//
// The links carry JSON lines; every request has a seq and gets one reply:
//     {"op":"hello"}                                       -> who, protocol, broker, catalog size
//     {"op":"catalog","kind":"vss"}                        -> every VSS leaf the Databroker serves
//     {"op":"vss","values":{"Vehicle.Speed":50}}           -> ack: accepted, unknown, rejected, clamped
//                                                             a null is a lost signal: "no value". Vehicle.IsMoving
//                                                             follows Vehicle.Speed (follows.h): ack: follows
//     {"op":"vss","values":{...},"term_ms":2000}           -> the same, and released by itself when it is not set
//                                                             again within that time: whoever sends it may die
//     The values of one message reach the Databroker, and its readers, in one.
//     {"op":"heard","paths":["Vehicle.Speed"],"ms":1000}   -> heard: those that somebody else publishes. It listens so
//                                                             long and says nothing itself meanwhile
//     {"op":"release","paths":["Vehicle.Speed"]}           -> stop publishing them (all: true for all;
//                                                             can: true also stops the CAN route's frames)
//     {"op":"actuators","provide":true,"echo":true}        -> claim the free actuators; follow requests
//     {"op":"feed","on":false,"period_ms":100}             -> gateway loss (nothing is published) / resume
//     {"op":"catalog","kind":"dbc"} / {"op":"set","values":{"PT_VehicleSpeed":50}} / {"op":"raw","id":1,"data":"00"}
// Unsolicited: {"op":"state",...} once a second, {"op":"actuate","values":{...}} on every
// actuation request, {"op":"hello"} when a link opens. What is set is published at once, and all
// that is set again every few seconds (--repeat-ms), until it is released: each update wakes every reader, and a car
// that stands still has nothing new to say.
#include <fcntl.h>
#include <getopt.h>
#include <netdb.h>
#include <netinet/tcp.h>
#include <poll.h>
#ifdef IVX_PROBE
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/un.h>
#endif
#include <sys/socket.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <list>
#include <optional>
#include <thread>
#include <utility>

#include "broker.h"
#include "can_route.h"
#include "follows.h"
#include "moving.h"
#ifdef IVX_PROBE
#include "probe.h"
#endif

using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;

namespace {
const char* const PORT = "/dev/virtio-ports/org.ivx.flexgw.0";
const int PROTOCOL = 3;  // 3: term_ms

bool parse(const std::string& text, Json::Value& out) {
    static const Json::CharReaderBuilder builder = [] {
        Json::CharReaderBuilder b;
        b["failIfExtra"] = true;
        return b;
    }();
    std::string errors;
    std::unique_ptr<Json::CharReader> reader(builder.newCharReader());
    return reader->parse(text.data(), text.data() + text.size(), &out, &errors);
}

void merge(Json::Value& into, const Json::Value& from) {
    for (const auto& name : from.getMemberNames()) into[name] = from[name];
}

// ---- the gateway

class Gateway {
public:
    Gateway(Broker& broker, std::unique_ptr<CanRoute> can, int period_ms, int repeat_ms, bool actuators)
        : broker(broker), can(std::move(can)), actuation(broker, events, actuators), period(period_ms), repeat(repeat_ms) {}

    void start(const Json::Value& values) { start_ = values; }  // set by themselves once the Databroker is there
    Json::Value handle(const Json::Value& req);
    Json::Value on_actuate(const Json::Value& values);
    void move();
    void cycle();
    Json::Value state() const;
#ifdef IVX_PROBE
    Json::Value laptop(const Json::Value& req, const probe::Car& car);
    void silent(const probe::Car& car);  // nothing of the laptop's stays
#endif

    Broker& broker;
    Events events;
    std::unique_ptr<CanRoute> can;
    Actuation actuation;
    std::chrono::milliseconds period, repeat;

private:
    Json::Value publish(const Json::Value& values);  // {path: error} for what the Databroker refused
    Json::Value vss(const Json::Value& values, int term_ms = 0);
    void expire();
    Json::Value catalog();
    void again();
    void follow(const Json::Value& moved);   // the car's own word for it from now on
    bool echo_ = true, feed_ = true;
    Moving moving_;
    Clock::time_point moved_ = Clock::now(), all_{};  // all_: when all values were published last
    std::weak_ptr<const Connection> told_;            // and to which Databroker
    Json::Value start_{Json::objectValue};
    Json::Value active_{Json::objectValue};   // path -> value: published when it changes, and all of them every `repeat` until released
    std::map<std::string, Clock::time_point> terms_;  // of those that are released by themselves
#ifdef IVX_PROBE
    Json::Value before_{Json::objectValue};   // what the car said of those before the laptop did: said again after it
    std::string car_before_;                  // and how it was, parked or not; empty: the laptop has not changed it
#endif
    Json::Value targets_{Json::objectValue};  // actuator -> the last requested value
    Json::UInt64 published_ = 0, errors_ = 0;
    std::string last_error_;
};

Json::Value Gateway::publish(const Json::Value& values) {
    Json::Value bad(Json::objectValue);
    std::string first;
    auto refuse = [&](const std::string& path, const std::string& reason) {
        if (bad.empty()) first = reason;
        bad[path] = reason;
    };
    auto paths = values.getMemberNames();
    if (!broker.connect()) {
        for (const auto& p : paths) bad[p] = "Databroker: " + broker.error();
        return bad;
    }
    auto c = broker.now();
    Json::Value known(Json::objectValue);
    for (const auto& p : paths) {
        if (c->leaves.count(p)) known[p] = values[p];
        else refuse(p, "not in the catalog");  // the Databroker came back with another one
    }
    if (!known.empty()) {
        std::map<std::string, std::string> refused;
        auto s = broker.publish(*c, known, refused);
        if (!s.ok())
            for (const auto& p : known.getMemberNames()) refused[p] = s.error_message();
        for (const auto& [p, reason] : refused) refuse(p, reason);
        published_ += known.size() - refused.size();
        if (s.error_code() == grpc::StatusCode::UNAVAILABLE || s.error_code() == grpc::StatusCode::UNAUTHENTICATED)
            broker.drop(s.error_message());
    }
    if (!bad.empty()) {
        errors_ += bad.size();
        last_error_ = first;
    }
    return bad;
}

Json::Value Gateway::vss(const Json::Value& values, int term_ms) {
    Json::Value accepted(Json::objectValue), unknown(Json::arrayValue), rejected(Json::objectValue),
        clamped(Json::objectValue);
    bool connected = broker.connect();
    auto c = broker.last();
    for (const auto& p : values.getMemberNames()) {
        if (!connected) {
            rejected[p] = "Databroker: " + broker.error();
            continue;
        }
        auto leaf = c->leaves.find(p);
        if (leaf == c->leaves.end()) {
            unknown.append(p);
            continue;
        }
        try {
            bool changed;
            Json::Value v = coerce(leaf->second, values[p], changed);
            if (changed) clamped[p] = v;
            accepted[p] = v;
        } catch (const Reject& e) {
            rejected[p] = e.what();
        }
    }
    std::string stands;
    Json::Value follow = follows(accepted, active_, stands);
    if (!stands.empty()) rejected[MOVING] = stands;
    merge(follow, windows(accepted, active_));
    if (connected)
        for (const auto& p : follow.getMemberNames())
            if (!c->leaves.count(p)) follow.removeMember(p);
    if (feed_ && !(accepted.empty() && follow.empty())) {
        Json::Value said = accepted;
        merge(said, follow);
        Json::Value bad = publish(said);
        for (const auto& p : bad.getMemberNames()) {
            if (follow.isMember(p)) {
                follow.removeMember(p);
                continue;
            }
            rejected[p] = bad[p];
            accepted.removeMember(p);
            clamped.removeMember(p);
        }
    }
    Json::Value kept = accepted;
    merge(kept, follow);
#ifdef IVX_PROBE
    for (const auto& p : kept.getMemberNames())
        if (term_ms <= 0) before_.removeMember(p);
        else if (!terms_.count(p) && active_.isMember(p)) before_[p] = active_[p];
#endif
    merge(active_, kept);
    for (const auto& p : kept.getMemberNames()) {
        moving_.said(p);
        if (term_ms > 0) terms_[p] = Clock::now() + std::chrono::milliseconds(term_ms);
        else terms_.erase(p);
    }
    Json::Value out;
    out["accepted"] = accepted;
    out["unknown"] = unknown;
    out["rejected"] = rejected;
    out["clamped"] = clamped;
    out["follows"] = follow;
    return out;
}

Json::Value Gateway::on_actuate(const Json::Value& values) {
    merge(targets_, values);
    Json::Value echoed(Json::objectValue);
    if (echo_ && feed_) {
        for (const auto& p : values.getMemberNames()) {
            // A lost signal stays lost: what was asked is no evidence of what the car did.
            bool lost = active_.isMember(p) && active_[p].isNull();
            if (values[p].isNull() || lost) continue;
            if (!moving_.asked(broker.last()->leaves, active_, p, values[p])) echoed[p] = values[p];
        }
        move();
        merge(echoed, windows(echoed, active_));
        Json::Value bad = publish(echoed);
        for (const auto& p : bad.getMemberNames()) echoed.removeMember(p);
        follow(echoed);
    }
    return echoed;
}

void Gateway::follow(const Json::Value& moved) {
    merge(active_, moved);
    for (const auto& p : moved.getMemberNames()) {
        terms_.erase(p);
#ifdef IVX_PROBE
        before_.removeMember(p);  // the car itself has moved it since
#endif
    }
}

void Gateway::move() {
    const auto now = Clock::now();
    const Json::Value moved = moving_.go(std::chrono::duration<double>(now - std::exchange(moved_, now)).count());
    if (moved.empty()) return;
    Json::Value said(Json::objectValue);
    for (const auto& p : moved.getMemberNames())
        if (!active_.isMember(p) || (!active_[p].isNull() && active_[p] != moved[p])) said[p] = moved[p];
    publish(said);
    follow(said);
}

void Gateway::expire() {
    size_t over = 0;
#ifdef IVX_PROBE
    Json::Value back(Json::objectValue);
#endif
    for (auto at = terms_.begin(); at != terms_.end();) {
        if (at->second > Clock::now()) {
            ++at;
            continue;
        }
#ifdef IVX_PROBE
        // What the car said before, or no value where it had none. A place stays: a car that stops driving stands where it is, and goes on
        // saying so, for a place that nobody says again is soon none (Navigation then waits for the car's position).
        if (!probe::stays(at->first)) active_.removeMember(at->first), back[at->first] = before_[at->first];
        before_.removeMember(at->first);
#else
        active_.removeMember(at->first);
#endif
        at = terms_.erase(at);
        ++over;
    }
    if (over) log("nobody set " + std::to_string(over) + " values again within their term: released");  // no value here: it may be a place
#ifdef IVX_PROBE
    // The Databroker takes "no value" for no signal of words: such a one is given back only when the start values have it (probe-start.json).
    if (const Json::Value kept = back.empty() ? Json::Value() : publish(back); !kept.empty())
        log(std::to_string(kept.size()) + " signals could not be given back, " + kept.getMemberNames()[0] + " the first");
    for (const auto& p : back.getMemberNames())
        if (!back[p].isNull()) active_[p] = back[p];
#endif
}

// Whoever sets or moves a value publishes it at once. All of them again only now and then: every update wakes every reader. A
// Databroker that is new, or was away, has none of them.
void Gateway::again() {
    const auto now = Clock::now();
    if (active_.empty() || (now - all_ < repeat && broker.now() && broker.now() == told_.lock())) return;
    publish(active_);
    told_ = broker.now();
    all_ = now;
}

void Gateway::cycle() {
    expire();
    if (!feed_) {
        told_.reset();  // all of them as soon as it is on
        moved_ = Clock::now();
        return;
    }
    move();
    if (!start_.empty() && broker.now()) {
        for (const auto& p : active_.getMemberNames()) start_.removeMember(p);  // what somebody has set meanwhile stays
        Json::Value done = vss(start_);
        if (broker.now()) {  // and else again when it is back
            log("start values: " + std::to_string(done["accepted"].size()) + (done["unknown"].empty() && done["rejected"].empty() ? "" :
                "; NOT taken: " + dump(done["unknown"]) + " " + dump(done["rejected"])));
            start_ = Json::Value(Json::objectValue);
        }
    }
    again();
    if (can) can->cycle();
}

Json::Value Gateway::state() const {
    Json::Value out, b;
    auto c = broker.last();
    b["addr"] = broker.addr;
    b["connected"] = broker.now() != nullptr;
    b["error"] = broker.error();
    b["version"] = c->version;
    b["leaves"] = Json::UInt64(c->leaves.size());
    b["sha256"] = c->sha;
    out["feed"] = feed_;
    out["period_ms"] = Json::Int64(period.count());
    out["repeat_ms"] = Json::Int64(repeat.count());
    out["published"] = published_;
    out["errors"] = errors_;
    out["last_error"] = last_error_;
    out["broker"] = b;
    out["vss"] = active_;
    out["targets"] = targets_;
    out["actuators"] = actuation.state();
    out["actuators"]["echo"] = echo_;
    out["can"] = can ? can->state() : Json::Value();
    return out;
}

Json::Value Gateway::catalog() {
    broker.connect();
    auto c = broker.last();
    Json::Value out(Json::arrayValue);
    for (const auto& [path, leaf] : c->leaves) {
        Json::Value l;
        l["path"] = path;
        l["type"] = leaf.type;
        l["datatype"] = leaf.datatype;
        l["unit"] = leaf.unit;
        l["min"] = leaf.min;
        l["max"] = leaf.max;
        l["allowed"] = leaf.allowed;
        l["description"] = leaf.description;
        out.append(l);
    }
    return out;
}

std::vector<uint8_t> hex(const std::string& text) {
    std::vector<uint8_t> out;
    std::string digits;
    for (char c : text) if (!isspace(static_cast<unsigned char>(c))) digits += c;
    if (digits.size() % 2 || digits.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos)
        throw std::runtime_error("data is not hexadecimal");
    for (size_t i = 0; i < digits.size(); i += 2) out.push_back(std::stoi(digits.substr(i, 2), nullptr, 16));
    return out;
}

Json::Value Gateway::handle(const Json::Value& req) {
    const std::string op = req.isObject() ? req["op"].asString() : "";
    Json::Value out;
    out["op"] = "ack";
    out["seq"] = req.isObject() ? req.get("seq", 0) : Json::Value(0);
    auto fail = [&](const std::string& reason) {
        out["op"] = "error";
        out["error"] = reason;
        return out;
    };
    const Json::Value values = req.isObject() && req["values"].isObject() ? req["values"] : Json::Value(Json::objectValue);
    try {
        if (op == "hello") {
            broker.connect();
            auto c = broker.last();
            out["op"] = "hello";
            out["gateway"] = "ivx-flexgw-sim";
            out["protocol"] = PROTOCOL;
            out["catalog"]["vss"] = Json::UInt64(c->leaves.size());
            out["catalog"]["vss_sha256"] = c->sha;
            out["catalog"]["dbc"] = can ? can->dbc : "";
            out["catalog"]["dbc_sha256"] = can ? can->sha : "";
        } else if (op == "catalog") {
            std::string kind = req.get("kind", "vss").asString();
            if (kind == "dbc") {
                if (!can) return fail("no CAN route on this platform");
                out["dbc"] = can->dbc;
                out["sha256"] = can->sha;
                out["signals"] = can->catalog();
            } else {
                Json::Value leaves = catalog();
                if (leaves.empty()) return fail("no catalog: Databroker " + (broker.error().empty() ? "not reached" : broker.error()));
                out["sha256"] = broker.last()->sha;
                out["broker"] = broker.last()->version;
                out["leaves"] = leaves;
                kind = "vss";
            }
            out["op"] = "catalog";
            out["kind"] = kind;
            return out;
        } else if (op == "vss") {
            merge(out, vss(values, req.get("term_ms", 0).asInt()));
        } else if (op == "heard") {
            if (!broker.connect()) return fail("Databroker: " + broker.error());
            auto c = broker.now();
            std::vector<std::string> paths;
            for (const auto& p : req["paths"]) {
                if (!c->leaves.count(p.asString())) return fail("no signal " + p.asString());
                paths.push_back(p.asString());
            }
            out["heard"] = Json::Value(Json::arrayValue);
            for (const auto& p : broker.heard(*c, paths, std::clamp(req["ms"].asInt(), 100, 3000))) out["heard"].append(p);
        } else if (op == "release") {
            if (req["all"].asBool()) active_ = Json::Value(Json::objectValue), terms_.clear(), moving_.stop();
            else for (const auto& path : req["paths"]) {
                // Without its speed nobody says whether it moves, and without a window's place not whether it is open.
                std::vector<std::string> gone{path.asString()};
                for (const auto& p : active_.getMemberNames())
                    if (followed(p) == gone[0]) gone.push_back(p);
                for (const auto& p : gone) active_.removeMember(p), terms_.erase(p), moving_.said(p);
            }
            if (req["can"].asBool() && can) can->clear();  // the CAN route's frames stop too
        } else if (op == "actuators") {
            if (req.isMember("echo")) echo_ = req["echo"].asBool();
            if (req.isMember("provide")) actuation.set_wanted(req["provide"].asBool());
        } else if (op == "feed") {
            if (req["period_ms"].asInt() > 0) period = std::chrono::milliseconds(req["period_ms"].asInt());
            if (req.isMember("on")) {
                feed_ = req["on"].asBool();
                log(feed_ ? "feed on" : "feed OFF (gateway loss)");
            }
        } else if (op == "set" || op == "raw") {
            if (!can) return fail("no CAN route on this platform");
            if (op == "set") merge(out, can->set(values, feed_));
            else if (!req.isMember("id")) return fail("no id");
            else can->raw(req["id"].asUInt(), hex(req["data"].asString()));
        } else if (op != "get") {
            return fail("unknown op '" + op + "'");
        }
    } catch (const std::exception& e) {
        return fail(e.what());
    }
    merge(out, state());
    return out;
}

#ifdef IVX_PROBE
// ---- the laptop: of all that this program can do, six questions (waiting/probe/protocol.md)

const int TERM_MS = 3000;
const auto LEFT = 10s;  // a laptop that says nothing for so long has lost its way here (Wi-Fi), and the next may come

Json::Value Gateway::laptop(const Json::Value& req, const probe::Car& car) {
    Json::Value out;
    const std::string op = req.isObject() && req["op"].isString() ? req["op"].asString() : "";
    out["seq"] = req.isObject() && req["seq"].isIntegral() ? req["seq"] : Json::Value(0);
    out["op"] = op;
    try {
        if (op == "hello") {
            broker.connect();
            out["gateway"] = "ivx-probe";
            out["protocol"] = PROTOCOL;
            out["term_ms"] = TERM_MS;
            out["broker"]["connected"] = broker.now() != nullptr;
        } else if (op == "read") {
            if (!broker.connect()) throw std::runtime_error("Databroker: " + broker.error());
            out["values"] = broker.read(*broker.now(), probe::reads());
        } else if (op == "vss") {
            if (!req["values"].isObject()) throw std::runtime_error("no values");
            Json::Value refused(Json::objectValue);
            const Json::Value values = probe::allowed(req["values"], refused);
            const int asked = req["term_ms"].isInt() ? req["term_ms"].asInt() : TERM_MS;
            out = vss(values, asked > 0 ? std::min(asked, TERM_MS) : TERM_MS);  // never for good
            merge(out["rejected"], refused);
            out["seq"] = req["seq"];
            out["op"] = "ack";
        } else if (op == "release") {
            for (auto& [path, until] : terms_)
                if (req["all"] == true || std::any_of(req["paths"].begin(), req["paths"].end(), [&, &its = path](const auto& p) {
                        return p == its || p == followed(its); }))
                    until = Clock::now();
            expire();
            out["op"] = "ack";
        } else if (op == "route") {
            merge(out, probe::route());
        } else if (op == "car") {
            const std::string was = car.now();
            if (req.isMember("state")) {
                car.set(req["state"].isString() ? req["state"].asString() : "");
                if (car_before_.empty()) car_before_ = was;
            }
            out["state"] = car.now();
        } else {
            throw std::runtime_error("unknown op: the probe does not do that");  // these first two words are what the other end forgives
        }
    } catch (const std::exception& e) {
        out = Json::Value();
        out["op"] = "error";
        out["seq"] = req.isObject() && req["seq"].isIntegral() ? req["seq"] : Json::Value(0);
        out["error"] = e.what();
    }
    return out;
}

void Gateway::silent(const probe::Car& car) {
    for (auto& [path, until] : terms_) until = Clock::now();
    expire();
    if (car_before_.empty()) return;
    try {
        car.set(car_before_);
        log("the laptop is silent: the car is " + car_before_ + " again");
        car_before_.clear();
    } catch (const std::exception& e) {
        log(std::string("the car's state: ") + e.what());
    }
}
#endif

// ---- the links: one JSON-lines peer each, the virtio-serial port or a TCP client

struct Link {
    std::string path, name, buffer, said;
    int fd = -1;
    bool tcp = false, greeted = false, cut = false;
    bool laptop = false;  // it came by the probe's own door
    Clock::time_point idle_until{};  // virtio: the host is not connected; look again then

    void open() {
        if (fd >= 0 || tcp || access(path.c_str(), F_OK) != 0) return;
        fd = ::open(path.c_str(), O_RDWR | O_NONBLOCK | O_CLOEXEC);
        const std::string how = fd >= 0 ? "link open " + path : "link " + path + ": " + strerror(errno);
        if (fd >= 0 || how != said) log(how);  // asked again at each round: said once
        said = how;
    }
    void close() {
        if (fd >= 0) ::close(fd);
        fd = -1;
        buffer.clear();
        greeted = cut = false;
    }
    // False when the peer is gone (virtio: not connected).
    bool read(std::vector<std::string>& lines, bool& failed) {
        char chunk[65536];
        ssize_t n = ::read(fd, chunk, sizeof chunk);
        if (n < 0) return failed = errno != EAGAIN && errno != EINTR, !failed;
        if (n == 0) return false;
        buffer.append(chunk, n);
        size_t from = 0, at;
        for (; (at = buffer.find('\n', from)) != std::string::npos; from = at + 1) {
            std::string line = buffer.substr(from, at - from);
            if (line.find_first_not_of(" \t\r") != std::string::npos) lines.push_back(line);
        }
        buffer.erase(0, from);
        return true;
    }
    void write(const Json::Value& message) {
        if (fd < 0) return;
        std::string data = (cut ? "\n" : "") + dump(message) + "\n";
        cut = false;
        auto until = Clock::now() + 2s;
        for (size_t at = 0; at < data.size();) {
            ssize_t n = tcp ? send(fd, data.data() + at, data.size() - at, MSG_NOSIGNAL)
                            : ::write(fd, data.data() + at, data.size() - at);
            if (n > 0) {
                at += n;
                continue;
            }
            if (n < 0 && errno == EINTR) continue;
            pollfd p{fd, POLLOUT, 0};
            // Nobody at the other end, or it does not read: the message is lost, and the next
            // one starts on a line of its own.
            if ((n < 0 && errno != EAGAIN) || Clock::now() >= until || (poll(&p, 1, 200) > 0 && (p.revents & (POLLHUP | POLLERR)))) {
                cut = at > 0;
                return;
            }
        }
    }
};

int listen_on(const std::string& where) {
    auto colon = where.rfind(':');
    if (colon == std::string::npos) throw std::runtime_error("--listen wants HOST:PORT");
    addrinfo hints{}, *found = nullptr;
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_flags = AI_PASSIVE;
    std::string host = where.substr(0, colon), port = where.substr(colon + 1);
    if (int e = getaddrinfo(host.empty() ? nullptr : host.c_str(), port.c_str(), &hints, &found))
        throw std::runtime_error(where + ": " + gai_strerror(e));
    int one = 1, fd = socket(found->ai_family, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    bool ok = fd >= 0 && bind(fd, found->ai_addr, found->ai_addrlen) == 0 && listen(fd, 16) == 0;
    freeaddrinfo(found);
    if (!ok) throw std::runtime_error(where + ": " + strerror(errno));
    return fd;
}

#ifdef IVX_PROBE
// ---- the probe's own door, and the way to it over ssh

sockaddr_un door_at(const std::string& path) {
    sockaddr_un at{};
    at.sun_family = AF_UNIX;
    if (path.empty() || path.size() >= sizeof at.sun_path) throw std::runtime_error("no path for a socket: " + path);
    memcpy(at.sun_path, path.c_str(), path.size());
    return at;
}

// Open to the group of its folder's (setgid), which is the relay's: who else is on the unit does not come in.
int listen_at(const std::string& path) {
    const auto at = door_at(path);
    unlink(path.c_str());
    const int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    const mode_t was = umask(0117);
    const bool ok = fd >= 0 && bind(fd, reinterpret_cast<const sockaddr*>(&at), sizeof at) == 0 && listen(fd, 4) == 0;
    const int error = errno;
    umask(was);
    if (!ok) throw std::runtime_error(path + ": " + strerror(error));
    return fd;
}

// What the probe's key may do, and all of it: this end's input to the door, the door's answers to this end's output. No word of the caller's
// is looked at, not as an argument and not in SSH_ORIGINAL_COMMAND.
int relay(const std::string& path) {
    const auto at = door_at(path);
    const int door = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (door < 0 || connect(door, reinterpret_cast<const sockaddr*>(&at), sizeof at)) {
        puts("{\"op\":\"error\",\"seq\":0,\"error\":\"the probe is not running on this unit\"}");
        fflush(stdout);
        return 1;
    }
    pollfd both[2] = {{0, POLLIN, 0}, {door, POLLIN, 0}};
    char chunk[65536];
    for (;;) {
        if (poll(both, 2, -1) < 0 && errno != EINTR) return 1;
        for (int i = 0; i < 2; i++) {
            if (!both[i].revents) continue;
            const ssize_t n = read(both[i].fd, chunk, sizeof chunk);
            if (n <= 0) return 0;  // either end is gone: so is this, and the probe sees it
            for (ssize_t at = 0, m; at < n; at += m)
                if ((m = write(i ? 1 : door, chunk + at, n - at)) <= 0) return 0;
        }
    }
}

// Its right is the token of the image's own stand-in, whose place it takes, and no other: where that is not there, or not for it to read, it
// says so once and waits.
void its_right(const std::string& token) {
    for (bool said = false; access(token.c_str(), R_OK); said = true) {
        if (!said) log("no right to say the vehicle's signals: " + token + ": " + strerror(errno) + "; this one waits");
        std::this_thread::sleep_for(2s);
    }
}

// The ONE writer of these signals: the image's own stand-in must not run, nor a second probe. Waits, and says so once.
void alone(const std::string& lock) {
    const int fd = open(lock.c_str(), O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);  // held as long as this runs
    if (fd < 0) throw std::runtime_error(lock + ": " + strerror(errno));
    for (bool said = false;; said = true) {
        const bool other = probe::runs("ivx-flexgw-sim");
        if (!other && flock(fd, LOCK_EX | LOCK_NB) == 0) return;
        if (!said) log(other ? "the image's own stand-in runs: this one waits until it is gone (the unit's next start)" : "another probe runs: this one waits");
        std::this_thread::sleep_for(2s);
    }
}
#endif

struct Options {
    std::string port = PORT, listen, broker = "127.0.0.1:55555", ca = "/etc/kuksa-val/CA.pem", server_name = "localhost",
                token = "/etc/ivx/vehicle/ivx-flexgw-sim.token", dbc = "/usr/share/dbc/agl-vcar.dbc", can = "can0",
#ifdef IVX_PROBE
                door, car = "/etc/ivx/vehicle-standin", lock, relay,
#endif
                start;
    int period_ms = 100, repeat_ms = 3000;
    bool no_actuators = false, request = false, watch = false;
};

void usage(FILE* to) {
    fputs("ivx-flexgw-sim [options]            the FlexRay gateway's stand-in, feeding the KUKSA ingestion\n"
#ifndef IVX_PROBE
          "ivx-flexgw-sim [options] --request v1|v2 PATH JSON   one request as an HMI makes it, for tests\n"
#endif
          "ivx-flexgw-sim [options] --watch PATH...   a line of JSON for every update that a reader gets, for tests\n"
          "  --port PATH         virtio-serial port to the emulator ('' for none)\n"
          "  --listen HOST:PORT  also accept JSON-lines clients (tests on a target)\n"
          "  --broker HOST:PORT  the Databroker (127.0.0.1:55555)\n"
          "  --ca FILE           its CA ('' for a Databroker without TLS)\n"
          "  --server-name NAME  the name in its certificate (localhost)\n"
          "  --token FILE        the token to show it\n"
          "  --dbc FILE          the CAN route's DBC ('' for none)\n"
          "  --can INTERFACE     the CAN route's interface (can0)\n"
          "  --period-ms N       the beat of what moves and of the CAN frames (100)\n"
          "  --repeat-ms N       how often all values are published again; what changes, at once (3000)\n"
          "  --start FILE        values to publish from the start, {\"PATH\": VALUE}, until others are set or released\n"
          "  --no-actuators      do not provide the free actuators\n"
#ifdef IVX_PROBE
          "  --door SOCKET       the laptop's door: one at a time, six questions\n"
          "  --car FILE          the vehicle's stand-in's file (/etc/ivx/vehicle-standin)\n"
          "  --lock FILE         begin only when no other writer runs, and hold this\n"
          "  --relay SOCKET      nothing but this end's input and output joined to that door\n"
#endif
          , to);
}

Options options(int argc, char** argv) {
    Options o;
    const option names[] = {{"port", 1, nullptr, 'p'}, {"listen", 1, nullptr, 'l'}, {"broker", 1, nullptr, 'b'},
                            {"ca", 1, nullptr, 'c'}, {"server-name", 1, nullptr, 's'}, {"token", 1, nullptr, 't'},
                            {"dbc", 1, nullptr, 'd'}, {"can", 1, nullptr, 'n'}, {"period-ms", 1, nullptr, 'm'}, {"repeat-ms", 1, nullptr, 'e'},
                            {"start", 1, nullptr, 'v'}, {"no-actuators", 0, nullptr, 'x'}, {"watch", 0, nullptr, 'w'}, {"help", 0, nullptr, 'h'},
#ifndef IVX_PROBE
                            {"request", 0, nullptr, 'r'},
#else
                            {"door", 1, nullptr, 'D'}, {"car", 1, nullptr, 'C'}, {"lock", 1, nullptr, 'L'}, {"relay", 1, nullptr, 'R'},
#endif
                            {}};
    for (int c; (c = getopt_long(argc, argv, "h", names, nullptr)) != -1;) {
        switch (c) {
            case 'p': o.port = optarg; break;
            case 'l': o.listen = optarg; break;
            case 'b': o.broker = optarg; break;
            case 'c': o.ca = optarg; break;
            case 's': o.server_name = optarg; break;
            case 't': o.token = optarg; break;
            case 'd': o.dbc = optarg; break;
            case 'n': o.can = optarg; break;
            case 'm': o.period_ms = atoi(optarg); break;
            case 'e': o.repeat_ms = atoi(optarg); break;
            case 'v': o.start = optarg; break;
            case 'x': o.no_actuators = true; break;
            case 'r': o.request = true; break;
            case 'w': o.watch = true; break;
#ifdef IVX_PROBE
            case 'D': o.door = optarg; break;
            case 'C': o.car = optarg; break;
            case 'L': o.lock = optarg; break;
            case 'R': o.relay = optarg; break;
#endif
            case 'h': usage(stdout); exit(0);
            default: usage(stderr); exit(2);
        }
    }
    if (o.period_ms <= 0 || o.repeat_ms <= 0 || (o.watch ? argc == optind : argc - optind != (o.request ? 3 : 0))) usage(stderr), exit(2);
    return o;
}

int run(const Options& o) {
#ifdef IVX_PROBE
    if (!o.token.empty()) its_right(o.token);
    if (!o.lock.empty()) alone(o.lock);
    const probe::Car car(o.car);
    const int door = o.door.empty() ? -1 : listen_at(o.door);
    auto heard = Clock::now();  // the laptop, last
    bool quiet = true;          // and nothing of it stands any more
    try {
        if (door >= 0 && car.now() != "parked") car.set("parked"), log("the car stood as a laptop had left it: parked");
    } catch (const std::exception& e) {
        log(std::string("the car's state: ") + e.what());
    }
#endif
    Broker broker(o.broker, o.ca, o.server_name, o.token);
    std::unique_ptr<CanRoute> can;
    std::string dbc;
    if (!o.dbc.empty() && read_file(o.dbc, dbc)) {
        try {
            can = std::make_unique<CanRoute>(o.dbc, dbc, sha256(dbc), o.can);
        } catch (const std::exception& e) {  // no interface, a DBC it cannot read: VSS only
            log(std::string("CAN route off: ") + e.what());
        }
    }
    int server = o.listen.empty() ? -1 : listen_on(o.listen);
    // The threads below never end; what they use must outlive the process's exit handlers.
    auto& gw = *new Gateway(broker, std::move(can), o.period_ms, o.repeat_ms, !o.no_actuators);
    if (!o.start.empty()) {
        std::string text;
        Json::Value values;
        if (!read_file(o.start, text) || !parse(text, values) || !values.isObject())
            throw std::runtime_error(o.start + ": not a file of {\"PATH\": VALUE}");
        gw.start(values);
    }
    auto& targets = *new V1Targets(broker, gw.events);
    broker.connect();
    std::thread([&gw] { gw.actuation.run(); }).detach();
    std::thread([&targets] { targets.run(); }).detach();

    std::list<Link> links;
    if (!o.port.empty()) {
        links.emplace_back();
        links.back().path = links.back().name = o.port;
    }
    log("Databroker " + o.broker + " (" + std::to_string(broker.last()->leaves.size()) + " VSS leaves); CAN route " +
        (gw.can ? o.dbc + " on " + o.can : "off") + "; links " + (o.port.empty() ? "-" : o.port) + " " + o.listen);
    auto broadcast = [&](const Json::Value& m) {
        for (auto& l : links) if (l.fd >= 0 && l.greeted && !l.laptop) l.write(m);
    };

    Json::Value hello;
    hello["op"] = "hello";
    auto next = Clock::now(), report = next + 1s;
    for (;;) {
        for (auto& l : links) {
            l.open();
            if (l.fd >= 0 && !l.greeted) l.write(gw.handle(hello)), l.greeted = true;
        }
        std::vector<pollfd> fds;
        auto now = Clock::now();
        for (auto& l : links) fds.push_back({l.idle_until <= now ? l.fd : -1, POLLIN, 0});
#ifdef IVX_PROBE
        fds.push_back({door, POLLIN, 0});
#endif
        fds.push_back({server, POLLIN, 0});
        auto wait = std::chrono::ceil<std::chrono::milliseconds>(std::min(next, report) - now).count();
        poll(fds.data(), fds.size(), gw.events.empty() ? std::clamp<long>(wait, 0, 100) : 0);

        size_t i = 0;
        for (auto l = links.begin(); l != links.end(); i++) {
            auto at = l++;
            if (fds[i].fd < 0 || !fds[i].revents) continue;
            std::vector<std::string> lines;
            bool failed = false;
            bool there = at->read(lines, failed);
            if (failed) log("link " + at->name + ": " + strerror(errno));
            if (!there) {
                if (at->tcp || failed) at->close();
                if (at->tcp) links.erase(at);
                else at->idle_until = Clock::now() + 200ms;
                continue;
            }
            for (const auto& line : lines) {
                Json::Value req, bad;
#ifdef IVX_PROBE
                if (at->laptop) {
                    heard = Clock::now(), quiet = false;
                    at->write(gw.laptop(parse(line, req) ? req : Json::Value(), car));
                    continue;
                }
#endif
                if (parse(line, req)) {
                    at->write(gw.handle(req));
                    continue;
                }
                bad["op"] = "error";
                bad["seq"] = 0;
                bad["error"] = "not JSON";
                at->write(bad);
            }
        }
#ifdef IVX_PROBE
        for (auto l = links.begin(); l != links.end();) {  // a line without an end is no question
            auto at = l++;
            const bool left = at->laptop && Clock::now() - heard > LEFT;
            if (left) log("the laptop has said nothing for 10 s: its place is free");
            if (left || (at->laptop && at->buffer.size() > 65536)) at->close(), links.erase(at);
        }
        if (fds[fds.size() - 2].revents) {
            const int fd = accept4(door, nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC);
            if (fd >= 0) {
                const bool taken = std::any_of(links.begin(), links.end(), [](const Link& l) { return l.laptop; });
                links.emplace_back();
                links.back().tcp = links.back().laptop = links.back().greeted = true;
                links.back().fd = fd;
                links.back().name = "the laptop";
                Json::Value first;
                first["op"] = taken ? "error" : "hello";
                if (taken) first["seq"] = 0, first["error"] = "another laptop leads this car";
                links.back().write(taken ? first : gw.laptop(first, car));
                if (!taken) heard = Clock::now();
                if (taken) links.back().close(), links.pop_back();
                log(taken ? "a second laptop: refused" : "a laptop is there");
            }
        }
        if (!quiet && Clock::now() - heard > std::chrono::milliseconds(TERM_MS)) gw.silent(car), quiet = true;
#endif
        if (fds.back().revents) {
            sockaddr_storage peer{};
            socklen_t size = sizeof peer;
            int fd = accept4(server, reinterpret_cast<sockaddr*>(&peer), &size, SOCK_NONBLOCK | SOCK_CLOEXEC);
            if (fd >= 0) {
                int one = 1;
                setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
                char host[64] = "", port[16] = "";
                getnameinfo(reinterpret_cast<sockaddr*>(&peer), size, host, sizeof host, port, sizeof port, NI_NUMERICHOST | NI_NUMERICSERV);
                links.emplace_back();
                links.back().tcp = true;
                links.back().fd = fd;
                links.back().name = std::string(host) + ":" + port;
                log("client " + links.back().name);
            }
        }
        for (Json::Value values; gw.events.get(values);) {
            Json::Value m;
            m["op"] = "actuate";
            m["seq"] = 0;
            m["echoed"] = gw.on_actuate(values);
            m["values"] = values;
#ifdef IVX_PROBE
            log("actuate: " + std::to_string(values.size()) + (m["echoed"].empty() ? "" : " echoed"));  // no value in a unit's log
#else
            log("actuate " + dump(values) + (m["echoed"].empty() ? "" : " echoed"));
#endif
            broadcast(m);
        }
        if (Clock::now() >= report) {
            if (!broker.now() && broker.connect()) gw.actuation.wake();
            Json::Value m = gw.state();
            m["op"] = "state";
            m["seq"] = 0;
            broadcast(m);
            report = Clock::now() + 1s;
        }
        if (Clock::now() >= next) {
            gw.cycle();
            next += gw.period;
            if (next < Clock::now()) next = Clock::now() + gw.period;
        }
    }
}
}  // namespace

#ifdef IVX_PROBE
#define ME "ivx-probe: "
#else
#define ME "ivx-flexgw-sim: "
#endif
void log(const std::string& text) { std::cerr << ME + text + "\n" << std::flush; }

int main(int argc, char** argv) {
#ifdef IVX_PROBE
    // By this name it is a key's command or a login's shell: then what stands behind it is the caller's, and nobody looks at it.
    const std::string name = argc ? argv[0] : "";
    if (name.find("ivx-probe-relay") != std::string::npos) {
        signal(SIGPIPE, SIG_IGN);
        return relay("/run/ivx-probe/probe.sock");
    }
#endif
    Options o = options(argc, argv);
    signal(SIGPIPE, SIG_IGN);
    try {
#ifdef IVX_PROBE
        if (!o.relay.empty()) return relay(o.relay);
#endif
        if (!o.request && !o.watch) return run(o);
        if (o.watch) {
            Broker broker(o.broker, o.ca, o.server_name, o.token);
            auto s = watch(broker, {argv + optind, argv + argc});
            throw std::runtime_error("the Databroker ended it: " + s.error_message());
        }
#ifndef IVX_PROBE
        Json::Value value;
        if (!parse(argv[optind + 2], value)) throw std::runtime_error("the value is not JSON");
        std::string api = argv[optind];
        if (api != "v1" && api != "v2") throw std::runtime_error("the interface is v1 or v2");
        Broker broker(o.broker, o.ca, o.server_name, o.token);
        auto s = request(broker, api, argv[optind + 1], value);
        if (!s.ok()) throw std::runtime_error(s.error_message());
        puts("ok");
#endif
        return 0;
    } catch (const std::exception& e) {
        log(e.what());
        return 1;
    }
}
