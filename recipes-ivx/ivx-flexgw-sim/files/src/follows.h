// SPDX-License-Identifier: MIT
// What the car says of itself by another signal: whether it moves (Vehicle.IsMoving), by its speed; whether a window is open, by where it stands.
#pragma once
#include <json/json.h>

#include <string>

extern const char* const SPEED;
extern const char* const MOVING;

// VALUES are what somebody sets now, NOW is what the car says already. What follows from them: IsMoving, where the speed is set and nobody
// says more; no value of it where the speed is lost. A lost signal that somebody set so stays lost. REFUSED says why when VALUES call it
// standing while the speed says otherwise: it is taken out of them. "It moves" at speed 0 is let be: a drive begins so.
Json::Value follows(Json::Value& values, const Json::Value& now, std::string& refused);

// The four windows: each whose Position is in VALUES is open (IsOpen) above 0 and shut at 0, unless VALUES say IsOpen of it themselves. As above:
// no value where the position is lost, and what somebody set as lost stays so.
Json::Value windows(const Json::Value& values, const Json::Value& now);

// The signal that PATH follows; empty: none. Who releases the one releases the other.
std::string followed(const std::string& path);
