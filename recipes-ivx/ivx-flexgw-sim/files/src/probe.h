// SPDX-License-Identifier: MIT
// The probe: this program on a test unit in a vehicle's stead, led by the demo's dashboard from a laptop (recipe ivx-probe; in no image and
// in no car). What the laptop may ask, and how far. Nothing here knows the Databroker.
#pragma once
#include <json/json.h>

#include <string>
#include <vector>

namespace probe {
// What `read` answers: a fixed list, the request names none. No place among them.
const std::vector<std::string>& reads();
// What of VALUES the laptop may set: each signal of a fixed list, within its own range or of its own words; null, a lost signal, for each.
// The rest goes into REFUSED, {path: why}.
Json::Value allowed(const Json::Value& values, Json::Value& refused);
// Of a place: it is set for a drive, and read back never.
bool is_place(const std::string& path);

// Whether the car keeps it when the laptop is gone: a place, but not the time at which a receiver had it.
bool stays(const std::string& path);

// The planned route, asked of Navigation over TIPC as the System UI asks it: {"planned":false}, or {"planned":true,"number","points",
// "digits":6,"polyline"}. Thrown: why it cannot be had. Never logged and never kept.
Json::Value route();
// Parts of a line, each an encoded polyline of 6 digits whose first point is absolute, as one. POINTS: how many it has.
std::string join(const std::vector<std::string>& parts, int& points);

// The made-up car's state, "car WORD" in the file of the vehicle's stand-in. Without that file, or without the stand-in running, there is
// a real car or none: refused.
class Car {
public:
    explicit Car(std::string file, std::string proc = "/proc") : file_(std::move(file)), proc_(std::move(proc)) {}
    std::string now() const;
    void set(const std::string& word) const;

private:
    std::string text() const;
    std::string file_, proc_;
};

// Whether a program called NAME runs.
bool runs(const std::string& name, const std::string& proc = "/proc");
}  // namespace probe
