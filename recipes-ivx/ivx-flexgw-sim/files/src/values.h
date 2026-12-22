// SPDX-License-Identifier: MIT
// VSS values: JSON <-> KUKSA v2 Value, checked against the Databroker's catalog.
#pragma once
#include <json/json.h>

#include <stdexcept>
#include <string>

struct Leaf {
    std::string path, type, datatype, unit, description;
    int id = 0;
    Json::Value min, max, allowed;  // null: none
};

struct Reject : std::runtime_error {
    using std::runtime_error::runtime_error;
};

std::string dump(const Json::Value& v);
// The value as the leaf wants it (null, "no value", for every leaf); clamped is set when it was changed. Reject when it cannot be the leaf's.
Json::Value coerce(const Leaf& leaf, const Json::Value& v, bool& clamped);
