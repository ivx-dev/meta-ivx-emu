// SPDX-License-Identifier: MIT
#include "can_route.h"

#include <linux/can.h>
#include <linux/can/raw.h>
#include <net/if.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <regex>
#include <sstream>
#include <stdexcept>

double DbcSignal::clamp(double v) const {
    if (min && v < *min) v = *min;
    if (max && v > *max) v = *max;
    return v;
}

std::vector<DbcMessage> parse_dbc(const std::string& text) {
    static const std::regex message(R"(^BO_\s+(\d+)\s+(\w+)\s*:\s*(\d+)\s+.*)");
    static const std::regex signal(
        R"re(^\s+SG_\s+(\w+)\s*(?:M|m\d+M?)?\s*:\s*(\d+)\|(\d+)@([01])([+-])\s*\(([^,]+),([^)]+)\)\s*\[([^|]*)\|([^\]]*)\]\s*"([^"]*)".*)re");
    static const std::regex start(R"re(^BA_\s+"GenSigStartValue"\s+SG_\s+(\d+)\s+(\w+)\s+([-+0-9.eE]+)\s*;.*)re");
    std::vector<DbcMessage> out;
    std::map<uint32_t, size_t> by_raw_id;
    std::istringstream in(text);
    std::string line;
    std::smatch m;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (std::regex_match(line, m, message)) {
            uint32_t raw = std::stoul(m[1]);
            if (raw == 0xC0000000u) continue;  // VECTOR__INDEPENDENT_SIG_MSG: not a frame
            by_raw_id[raw] = out.size();
            out.push_back({m[2], raw & 0x1FFFFFFF, (raw & 0x80000000u) != 0, std::stoi(m[3]), {}});
        } else if (!out.empty() && std::regex_match(line, m, signal)) {
            DbcSignal s;
            s.name = m[1];
            s.start = std::stoi(m[2]);
            s.length = std::stoi(m[3]);
            s.little = m[4] == "1";
            s.is_signed = m[5] == "-";
            s.factor = std::stod(m[6]);
            s.offset = std::stod(m[7]);
            double lo = std::stod(m[8]), hi = std::stod(m[9]);
            if (lo != 0 || hi != 0) s.min = lo, s.max = hi;  // [0|0]: no range given
            s.unit = m[10];
            out.back().signals.push_back(s);
        } else if (std::regex_match(line, m, start)) {
            auto at = by_raw_id.find(std::stoul(m[1]));
            if (at == by_raw_id.end()) continue;
            for (auto& s : out[at->second].signals)
                if (s.name == m[2]) s.initial = std::stod(m[3]) * s.factor + s.offset;
        }
    }
    return out;
}

std::vector<uint8_t> encode(const DbcMessage& m, const std::map<std::string, double>& values) {
    std::vector<uint8_t> data(m.size);
    for (const auto& s : m.signals) {
        auto v = values.find(s.name);
        double physical = v == values.end() ? 0 : v->second;
        double limit = std::ldexp(1.0, s.length - (s.is_signed ? 1 : 0));
        double raw = std::nearbyint((physical - s.offset) / s.factor);
        raw = std::min(std::max(raw, s.is_signed ? -limit : 0.0), limit - 1);
        uint64_t bits = raw < 0 ? static_cast<uint64_t>(static_cast<int64_t>(raw))
                      : raw >= 9223372036854775808.0 ? static_cast<uint64_t>(raw) : static_cast<uint64_t>(static_cast<int64_t>(raw));
        // Intel: start is the lowest bit. Motorola: start is the highest, then down through the bytes.
        int at = s.start;
        for (int i = 0; i < s.length; i++) {
            int bit = s.little ? i : s.length - 1 - i;
            if (at / 8 < m.size && (bits >> bit & 1)) data[at / 8] |= 1 << (at % 8);
            if (s.little) at++;
            else at = at % 8 ? at - 1 : at + 15;
        }
    }
    return data;
}

CanRoute::CanRoute(const std::string& path, const std::string& text, const std::string& digest, const std::string& iface)
    : dbc(path), sha(digest), iface_(iface) {
    for (auto& m : parse_dbc(text)) {
        order_.push_back(m.name);
        for (auto& s : m.signals) values_[m.name][s.name] = s.clamp(s.initial);
        messages_[m.name] = m;
    }
    fd_ = socket(PF_CAN, SOCK_RAW | SOCK_CLOEXEC, CAN_RAW);
    ifreq ifr{};
    snprintf(ifr.ifr_name, sizeof ifr.ifr_name, "%s", iface.c_str());
    sockaddr_can addr{};
    addr.can_family = AF_CAN;
    if (fd_ < 0 || ioctl(fd_, SIOCGIFINDEX, &ifr) < 0 ||
        (addr.can_ifindex = ifr.ifr_ifindex, bind(fd_, reinterpret_cast<sockaddr*>(&addr), sizeof addr)) < 0) {
        std::string why = std::string(iface) + ": " + strerror(errno);
        if (fd_ >= 0) close(fd_);
        fd_ = -1;
        throw std::runtime_error(why);
    }
    setsockopt(fd_, SOL_CAN_RAW, CAN_RAW_FILTER, nullptr, 0);  // send only
}

CanRoute::~CanRoute() { if (fd_ >= 0) close(fd_); }

void CanRoute::frame(uint32_t id, bool extended, const std::vector<uint8_t>& data) {
    can_frame f{};
    if (data.size() > sizeof f.data) throw std::runtime_error("more than 8 bytes");
    f.can_id = id | (extended ? CAN_EFF_FLAG : 0);
    f.can_dlc = data.size();
    std::copy(data.begin(), data.end(), f.data);
    if (write(fd_, &f, sizeof f) != sizeof f) throw std::runtime_error(strerror(errno));
    frames_++;
}

void CanRoute::send(const std::string& name) {
    const auto& m = messages_.at(name);
    try {
        frame(m.id, m.extended, encode(m, values_[name]));
    } catch (const std::exception& e) {
        errors_++;
        fprintf(stderr, "ivx-flexgw-sim: send %s %s\n", name.c_str(), e.what());
    }
}

void CanRoute::raw(uint32_t id, const std::vector<uint8_t>& data) { frame(id, id > 0x7FF, data); }

void CanRoute::cycle() { for (const auto& name : active_) send(name); }

Json::Value CanRoute::catalog() const {
    Json::Value out(Json::arrayValue);
    for (const auto& name : order_) {
        const auto& m = messages_.at(name);
        for (const auto& s : m.signals) {
            Json::Value v;
            v["name"] = s.name;
            v["message"] = m.name;
            v["frame_id"] = m.id;
            v["unit"] = s.unit;
            v["min"] = s.min ? Json::Value(*s.min) : Json::Value();
            v["max"] = s.max ? Json::Value(*s.max) : Json::Value();
            out.append(v);
        }
    }
    return out;
}

Json::Value CanRoute::set(const Json::Value& values, bool feed) {
    Json::Value unknown(Json::arrayValue), clamped(Json::objectValue), sent(Json::arrayValue);
    std::vector<std::string> touched;
    for (const auto& name : values.getMemberNames()) {
        const auto& v = values[name];
        const DbcSignal* signal = nullptr;
        std::string message;
        for (const auto& [mname, m] : messages_)
            for (const auto& s : m.signals)
                if (s.name == name) signal = &s, message = mname;
        double d = 0;
        bool number = v.isNumeric() || v.isBool();
        if (number) d = v.asDouble();
        else if (v.isString()) {
            char* end;
            std::string text = v.asString();
            d = strtod(text.c_str(), &end);
            number = !text.empty() && !*end;
        }
        if (!signal || !number) {
            unknown.append(name);
            continue;
        }
        double c = signal->clamp(d);
        if (c != d) clamped[name] = c;
        values_[message][name] = c;
        active_.insert(message);
        if (std::find(touched.begin(), touched.end(), message) == touched.end()) touched.push_back(message);
    }
    if (feed) for (const auto& m : touched) send(m), sent.append(m);
    Json::Value out;
    out["sent"] = sent;
    out["unknown"] = unknown;
    out["clamped"] = clamped;
    return out;
}

Json::Value CanRoute::state() const {
    Json::Value out, now(Json::objectValue);
    for (const auto& m : active_) for (const auto& [name, v] : values_.at(m)) now[name] = v;
    out["iface"] = iface_;
    out["dbc"] = dbc;
    out["frames"] = frames_;
    out["errors"] = errors_;
    out["values"] = now;
    return out;
}
