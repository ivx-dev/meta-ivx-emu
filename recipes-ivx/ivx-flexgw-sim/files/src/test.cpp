// SPDX-License-Identifier: MIT
// The parts that need no Databroker: value checks and the CAN frames.
#include <cstdio>
#include <cstdlib>

#include "can_route.h"
#include "values.h"

static int failures = 0;
static void is(const std::string& what, const std::string& got, const std::string& wanted) {
    if (got == wanted) return;
    printf("FAIL %s: %s, not %s\n", what.c_str(), got.c_str(), wanted.c_str());
    failures++;
}

static std::string as(const std::string& type, const Json::Value& v, Json::Value min = {}, Json::Value max = {}, Json::Value allowed = {}) {
    Leaf leaf;
    leaf.datatype = type;
    leaf.min = min, leaf.max = max, leaf.allowed = allowed;
    try {
        bool clamped;
        std::string out = dump(coerce(leaf, v, clamped));
        return clamped ? out + " clamped" : out;
    } catch (const Reject&) {
        return "rejected";
    }
}

static std::string bytes(const DbcMessage& m, const std::map<std::string, double>& values) {
    std::string out;
    for (auto b : encode(m, values)) {
        char h[3];
        snprintf(h, sizeof h, "%02x", b);
        out += h;
    }
    return out;
}

int main() {
    Json::Value fuels(Json::arrayValue);
    fuels.append("E85");
    fuels.append("GASOLINE");
    is("bool", as("boolean", "On"), "true");
    is("bool 0", as("boolean", 0), "false");
    is("bool 2", as("boolean", 2), "rejected");
    is("uint8", as("uint8", 150, Json::Value(), 100u), "100 clamped");
    is("uint8 low", as("uint8", -1), "0 clamped");
    is("uint8 high", as("uint8", 300), "255 clamped");
    is("uint8 text", as("uint8", "7"), "7");
    is("uint8 word", as("uint8", "x"), "rejected");
    is("int8 half", as("int8", 2.5), "2 clamped");
    is("int64", as("int64", Json::Int64(9007199254740993)), "9007199254740993");
    is("int64 min", as("int64", -1e30), "-9223372036854775808 clamped");
    is("uint64 max", as("uint64", 1e30), "18446744073709551615 clamped");
    is("float", as("float", 42.5), "42.5");
    is("float max", as("float", 99, Json::Value(), 50), "50.0 clamped");
    is("string", as("string", 5), "\"5\"");
    is("allowed", as("string", "E85", {}, {}, fuels), "\"E85\"");
    is("not allowed", as("string", "WATER", {}, {}, fuels), "rejected");
    is("list", as("string[]", "E85, GASOLINE", {}, {}, fuels), "[\"E85\",\"GASOLINE\"]");
    is("list not allowed", as("string[]", "E85,WATER", {}, {}, fuels), "rejected");
    is("numbers", as("uint8[]", "1,2"), "[1,2]");
    is("json", as("uint8[]", "[1,2]"), "[1,2]");
    is("not a list", as("uint8[]", 5), "rejected");
    is("no value", as("float", Json::Value(), 1, 50), "null");
    is("no value, list", as("string[]", Json::Value(), {}, {}, fuels), "null");
    is("timestamp", as("timestamp", 5), "rejected");

    auto m = parse_dbc("BO_ 3221225472 VECTOR__INDEPENDENT_SIG_MSG: 0 Vector__XXX\n SG_ None : 0|8@1+ (1,0) [0|0] \"\" X\n"
                       "BO_ 2147484009 M: 8 X\n"
                       " SG_ Intel : 4|12@1+ (0.5,0) [0|100] \"km/h\" X\n"
                       " SG_ Motorola : 23|16@0- (1,-10) [0|0] \"\" X\r\n"
                       "BA_ \"GenSigStartValue\" SG_ 2147484009 Intel 8;\n");
    is("messages", std::to_string(m.size()), "1");
    if (m.size() != 1 || m[0].signals.size() != 2) return 1;
    is("id", std::to_string(m[0].id) + (m[0].extended ? "x" : ""), "361x");
    is("initial", std::to_string(m[0].signals[0].initial), "4.000000");
    is("range", m[0].signals[1].max ? "yes" : "no", "no");
    is("frame", bytes(m[0], {{"Intel", 1000.0 / 16}, {"Motorola", -11}}), "d007ffff00000000");
    is("frame, too much", bytes(m[0], {{"Intel", 1e9}, {"Motorola", -10}}), "f0ff000000000000");
    if (!failures) puts("ok");
    return failures != 0;
}
