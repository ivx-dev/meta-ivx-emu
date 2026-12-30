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
    if (connected && !c->leaves.count(MOVING)) follow.clear();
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
        Json::Value bad = publish(echoed);
        for (const auto& p : bad.getMemberNames()) echoed.removeMember(p);
        follow(echoed);
    }
    return echoed;
}

void Gateway::follow(const Json::Value& moved) {
    merge(active_, moved);
    for (const auto& p : moved.getMemberNames()) terms_.erase(p);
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
    for (auto at = terms_.begin(); at != terms_.end();) {
        if (at->second > Clock::now()) {
            ++at;
            continue;
        }
        active_.removeMember(at->first);
        at = terms_.erase(at);
        ++over;
    }
    if (over) log("nobody set " + std::to_string(over) + " values again within their term: released");  // no value here: it may be a place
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
            log("start values: " + dump(done["accepted"]) + (done["unknown"].empty() && done["rejected"].empty() ? "" :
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
                // Without its speed nobody says whether it moves.
                for (const std::string& p : {path.asString(), std::string(path.asString() == SPEED ? MOVING : "")})
                    active_.removeMember(p), terms_.erase(p), moving_.said(p);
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

// ---- the links: one JSON-lines peer each, the virtio-serial port or a TCP client

struct Link {
    std::string path, name, buffer;
    int fd = -1;
    bool tcp = false, greeted = false, cut = false;
    Clock::time_point idle_until{};  // virtio: the host is not connected; look again then

    void open() {
        if (fd >= 0 || tcp || access(path.c_str(), F_OK) != 0) return;
        fd = ::open(path.c_str(), O_RDWR | O_NONBLOCK | O_CLOEXEC);
        log(fd >= 0 ? "link open " + path : "link " + path + ": " + strerror(errno));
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

struct Options {
    std::string port = PORT, listen, broker = "127.0.0.1:55555", ca = "/etc/kuksa-val/CA.pem", server_name = "localhost",
                token = "/etc/ivx/vehicle/ivx-flexgw-sim.token", dbc = "/usr/share/dbc/agl-vcar.dbc", can = "can0", start;
    int period_ms = 100, repeat_ms = 3000;
    bool no_actuators = false, request = false, watch = false;
};

void usage(FILE* to) {
    fputs("ivx-flexgw-sim [options]            the FlexRay gateway's stand-in, feeding the KUKSA ingestion\n"
          "ivx-flexgw-sim [options] --request v1|v2 PATH JSON   one request as an HMI makes it, for tests\n"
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
          "  --no-actuators      do not provide the free actuators\n", to);
}

Options options(int argc, char** argv) {
    Options o;
    const option names[] = {{"port", 1, nullptr, 'p'}, {"listen", 1, nullptr, 'l'}, {"broker", 1, nullptr, 'b'},
                            {"ca", 1, nullptr, 'c'}, {"server-name", 1, nullptr, 's'}, {"token", 1, nullptr, 't'},
                            {"dbc", 1, nullptr, 'd'}, {"can", 1, nullptr, 'n'}, {"period-ms", 1, nullptr, 'm'}, {"repeat-ms", 1, nullptr, 'e'},
                            {"start", 1, nullptr, 'v'}, {"no-actuators", 0, nullptr, 'x'}, {"request", 0, nullptr, 'r'}, {"watch", 0, nullptr, 'w'}, {"help", 0, nullptr, 'h'}, {}};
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
            case 'h': usage(stdout); exit(0);
            default: usage(stderr); exit(2);
        }
    }
    if (o.period_ms <= 0 || o.repeat_ms <= 0 || (o.watch ? argc == optind : argc - optind != (o.request ? 3 : 0))) usage(stderr), exit(2);
    return o;
}

int run(const Options& o) {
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
        for (auto& l : links) if (l.fd >= 0 && l.greeted) l.write(m);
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
            log("actuate " + dump(values) + (m["echoed"].empty() ? "" : " echoed"));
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

void log(const std::string& text) { std::cerr << "ivx-flexgw-sim: " + text + "\n" << std::flush; }

int main(int argc, char** argv) {
    Options o = options(argc, argv);
    signal(SIGPIPE, SIG_IGN);
    try {
        if (!o.request && !o.watch) return run(o);
        if (o.watch) {
            Broker broker(o.broker, o.ca, o.server_name, o.token);
            auto s = watch(broker, {argv + optind, argv + argc});
            throw std::runtime_error("the Databroker ended it: " + s.error_message());
        }
        Json::Value value;
        if (!parse(argv[optind + 2], value)) throw std::runtime_error("the value is not JSON");
        std::string api = argv[optind];
        if (api != "v1" && api != "v2") throw std::runtime_error("the interface is v1 or v2");
        Broker broker(o.broker, o.ca, o.server_name, o.token);
        auto s = request(broker, api, argv[optind + 1], value);
        if (!s.ok()) throw std::runtime_error(s.error_message());
        puts("ok");
        return 0;
    } catch (const std::exception& e) {
        log(e.what());
        return 1;
    }
}
