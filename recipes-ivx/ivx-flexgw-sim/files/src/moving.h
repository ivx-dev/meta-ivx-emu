// SPDX-License-Identifier: MIT
// The car's parts that move: windows, roof, shades, doors, trunk, hood, seats. Asked to move, they take their time, say on the way
// where they stand, and stop where they are told. Which there are is read from the catalog: a branch with a Switch of the sliding kind
// and a Position; and a seat's millimetres.
#pragma once
#include <map>
#include <string>

#include "values.h"

class Moving {
public:
    using Leaves = std::map<std::string, Leaf>;
    static constexpr double Percent = 25, Millimetres = 50;  // a second

    // A request. False: no part that moves, the caller answers it. `now`: what the car says of itself; a null in it is a lost signal, and
    // a part whose place is lost does not move.
    bool asked(const Leaves& leaves, const Json::Value& now, const std::string& path, const Json::Value& value);
    // Somebody else has said where it stands, or its signals are released: it goes nowhere by itself any more.
    void said(const std::string& path);
    void stop() { parts_.clear(); }
    // So much time has gone: what the car says now of those that move.
    Json::Value go(double seconds);

private:
    struct Part {
        double at = 0, goal = 0;
        std::string word;           // of its Switch
        bool seat = false, opens = false;
    };
    std::map<std::string, Part> parts_;  // by its branch, "Vehicle.Cabin.Sunroof."; only those under way
};
