// SPDX-License-Identifier: MIT
// The CAN route of ivx-flexgw-sim: the frames of a DBC file on a SocketCAN interface.
#pragma once
#include <json/json.h>

#include <cstdint>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <vector>

struct DbcSignal {
    std::string name, unit;
    int start = 0, length = 0;
    bool little = true, is_signed = false;
    double factor = 1, offset = 0, initial = 0;
    std::optional<double> min, max;
    double clamp(double v) const;
};

struct DbcMessage {
    std::string name;
    uint32_t id = 0;
    bool extended = false;
    int size = 0;
    std::vector<DbcSignal> signals;
};

std::vector<DbcMessage> parse_dbc(const std::string& text);
// The frame's bytes for the signals' physical values.
std::vector<uint8_t> encode(const DbcMessage& m, const std::map<std::string, double>& values);

class CanRoute {
public:
    CanRoute(const std::string& dbc, const std::string& text, const std::string& sha, const std::string& iface);
    ~CanRoute();
    Json::Value catalog() const;
    Json::Value set(const Json::Value& values, bool feed);
    void raw(uint32_t id, const std::vector<uint8_t>& data);
    void cycle();
    void clear() { active_.clear(); }
    Json::Value state() const;
    const std::string dbc, sha;

private:
    void send(const std::string& message);
    void frame(uint32_t id, bool extended, const std::vector<uint8_t>& data);
    std::map<std::string, DbcMessage> messages_;
    std::vector<std::string> order_;
    std::map<std::string, std::map<std::string, double>> values_;
    std::set<std::string> active_;
    std::string iface_;
    int fd_ = -1;
    Json::UInt64 frames_ = 0, errors_ = 0;
};
