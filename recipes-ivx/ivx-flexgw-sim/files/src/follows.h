// SPDX-License-Identifier: MIT
// What the car says of itself by another signal: whether it moves (Vehicle.IsMoving), by its speed.
#pragma once
#include <json/json.h>

#include <string>

extern const char* const SPEED;
extern const char* const MOVING;

// VALUES are what somebody sets now, NOW is what the car says already. What follows from them: IsMoving, where the speed is set and nobody
// says more; no value of it where the speed is lost. A lost signal that somebody set so stays lost. REFUSED says why when VALUES call it
// standing while the speed says otherwise: it is taken out of them. "It moves" at speed 0 is let be: a drive begins so.
Json::Value follows(Json::Value& values, const Json::Value& now, std::string& refused);
