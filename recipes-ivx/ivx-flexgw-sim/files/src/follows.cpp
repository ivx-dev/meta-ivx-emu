// SPDX-License-Identifier: MIT
#include "follows.h"

const char* const SPEED = "Vehicle.Speed";
const char* const MOVING = "Vehicle.IsMoving";

Json::Value follows(Json::Value& values, const Json::Value& now, std::string& refused) {
    Json::Value out(Json::objectValue);
    refused.clear();
    const bool set = values.isMember(SPEED);
    const Json::Value speed = set ? values[SPEED] : now.isMember(SPEED) ? now[SPEED] : Json::Value();
    const bool moves = !speed.isNull() && speed.asDouble() != 0;
    if (values.isMember(MOVING)) {
        if (values[MOVING].isNull() || values[MOVING].asBool() || !moves) return out;
        refused = std::string(SPEED) + " says that it moves";
        values.removeMember(MOVING);
        if (!now.isMember(MOVING) || now[MOVING].isNull() || !now[MOVING].asBool()) out[MOVING] = true;
        return out;
    }
    if (!set) return out;
    // Lost by hand: there is no value of it although the speed has one, or although nobody has set a speed.
    const bool lost = now.isMember(MOVING) && now[MOVING].isNull() && !(now.isMember(SPEED) && now[SPEED].isNull());
    if (lost) return out;
    out[MOVING] = speed.isNull() ? Json::Value() : Json::Value(moves);
    return out;
}

namespace {
const char* const WINDOWS[] = {"Row1.DriverSide", "Row1.PassengerSide", "Row2.DriverSide", "Row2.PassengerSide"};
std::string window(const std::string& which, const char* leaf) { return "Vehicle.Cabin.Door." + which + ".Window." + leaf; }
}  // namespace

Json::Value windows(const Json::Value& values, const Json::Value& now) {
    Json::Value out(Json::objectValue);
    for (const std::string which : WINDOWS) {
        const std::string at = window(which, "Position"), open = window(which, "IsOpen");
        if (!values.isMember(at) || values.isMember(open)) continue;
        if (now.isMember(open) && now[open].isNull() && !(now.isMember(at) && now[at].isNull())) continue;
        out[open] = values[at].isNull() ? Json::Value() : Json::Value(values[at].asDouble() > 0);
    }
    return out;
}

std::string followed(const std::string& path) {
    if (path == MOVING) return SPEED;
    for (const std::string which : WINDOWS)
        if (path == window(which, "IsOpen")) return window(which, "Position");
    return "";
}
