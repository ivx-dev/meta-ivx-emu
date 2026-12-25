// SPDX-License-Identifier: MIT
#include "moving.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace {
std::string branch(const std::string& path) { return path.substr(0, path.rfind('.') + 1); }

bool sliding(const Moving::Leaves& leaves, const std::string& b) {
    const auto one = leaves.find(b + "Switch");
    if (one == leaves.end() || !leaves.count(b + "Position") || !one->second.allowed.isArray()) return false;
    for (const auto& word : one->second.allowed)
        if (word == "ONE_SHOT_OPEN") return true;
    return false;
}
}  // namespace

bool Moving::asked(const Leaves& leaves, const Json::Value& now, const std::string& path, const Json::Value& value) {
    const auto leaf = leaves.find(path);
    if (leaf == leaves.end() || value.isNull()) return false;
    const std::string name = path.substr(path.rfind('.') + 1);
    if (path.find(".Cabin.Seat.") != path.npos && leaf->second.unit == "mm") {
        if (now.isMember(path) && now[path].isNull()) return true;
        if (!now.isMember(path)) return false;  // nobody knows from where it goes
        auto& part = parts_[path];
        part.seat = true;
        part.at = now[path].asDouble();
        part.goal = value.asDouble();
        return true;
    }
    const std::string b = branch(path);
    if ((name != "Switch" && name != "Position" && name != "IsOpen") || !sliding(leaves, b)) return false;
    const std::string place = b + "Position";
    if (now.isMember(place) && now[place].isNull()) return true;
    auto [found, fresh] = parts_.try_emplace(b);
    Part& part = found->second;
    if (fresh) part.at = now.isMember(place) ? now[place].asDouble() : 0;  // shut, if nobody has said
    part.opens = leaves.count(b + "IsOpen");
    if (name == "Position") {
        part.goal = value.asDouble();
        part.word = "INACTIVE";
    } else if (name == "IsOpen") {
        part.goal = value.asBool() ? 100 : 0;
        part.word = "INACTIVE";
    } else {
        part.word = value.asString();
        part.goal = part.word == "OPEN" || part.word == "ONE_SHOT_OPEN" ? 100 : part.word == "TILT_UP" ? -100 : part.word == "INACTIVE" ? std::round(part.at) : 0;
    }
    return true;
}

void Moving::said(const std::string& path) {
    parts_.erase(path);
    const std::string name = path.substr(path.rfind('.') + 1);
    if (name == "Position" || name == "Switch" || name == "IsOpen") parts_.erase(branch(path));
}

Json::Value Moving::go(double seconds) {
    Json::Value out(Json::objectValue);
    for (auto it = parts_.begin(); it != parts_.end();) {
        const auto& b = it->first;
        Part& part = it->second;
        const double way = seconds * (part.seat ? Millimetres : Percent);
        part.at += std::clamp(part.goal - part.at, -way, way);
        const bool there = part.at == part.goal;
        const int at = int(std::lround(part.at));
        if (part.seat) {
            out[b] = at;
        } else {
            // A press that lasts is over when the hand says so; one that was meant for all of the way, when the way is done.
            if (there && part.word.rfind("ONE_SHOT_", 0) == 0) part.word = "INACTIVE";
            out[b + "Position"] = at;
            out[b + "Switch"] = part.word;
            if (part.opens) out[b + "IsOpen"] = at != 0;
        }
        it = there ? parts_.erase(it) : std::next(it);
    }
    return out;
}
