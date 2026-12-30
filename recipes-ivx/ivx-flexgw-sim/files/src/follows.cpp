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
