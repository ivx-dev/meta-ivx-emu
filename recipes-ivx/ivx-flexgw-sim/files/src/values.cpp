// SPDX-License-Identifier: MIT
#include "values.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <map>
#include <sstream>

namespace {
const std::map<std::string, std::pair<int, bool>> INTS = {  // bits, signed
    {"int8", {8, true}}, {"int16", {16, true}}, {"int32", {32, true}}, {"int64", {64, true}},
    {"uint8", {8, false}}, {"uint16", {16, false}}, {"uint32", {32, false}}, {"uint64", {64, false}}};

std::string trimmed(const std::string& s) {
    auto a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
    return a == std::string::npos ? "" : s.substr(a, b - a + 1);
}

double number(const Json::Value& v) {
    if (v.isBool()) return v.asBool();
    if (v.isNumeric()) return v.asDouble();
    if (v.isString()) {
        std::string s = trimmed(v.asString());
        char* end;
        double d = strtod(s.c_str(), &end);
        if (!s.empty() && !*end && !std::isnan(d)) return d;
    }
    throw Reject("not a number: " + dump(v));
}

Json::Value scalar(const std::string& type, const Json::Value& v, bool& clamped) {
    if (type == "boolean") {
        if (v.isBool()) return v;
        if (v.isNumeric() && (v.asDouble() == 0 || v.asDouble() == 1)) return v.asDouble() == 1;
        if (v.isString()) {
            std::string s = trimmed(v.asString());
            std::transform(s.begin(), s.end(), s.begin(), [](unsigned char c) { return std::tolower(c); });
            if (s == "true" || s == "1" || s == "on") return true;
            if (s == "false" || s == "0" || s == "off") return false;
        }
        throw Reject("not a boolean: " + dump(v));
    }
    if (type == "string") {
        if (v.isObject() || v.isArray()) throw Reject("not a string: " + dump(v));
        return v.isString() ? v : Json::Value(dump(v));
    }
    if (auto t = INTS.find(type); t != INTS.end()) {
        auto [bits, is_signed] = t->second;
        // Whole numbers of 64 bits as they are: a double would lose the last digits.
        if (bits == 64 && v.type() != Json::realValue && (is_signed ? v.isInt64() : v.isUInt64()))
            return is_signed ? Json::Value(v.asInt64()) : Json::Value(v.asUInt64());
        double f = number(v), n = std::nearbyint(f);
        double hi = std::ldexp(1.0, is_signed ? bits - 1 : bits), lo = is_signed ? -hi : 0;  // hi is one too many
        if (n != f || n < lo || n >= hi) clamped = true;
        if (is_signed) {
            if (n < lo) return Json::Int64(bits == 64 ? INT64_MIN : static_cast<int64_t>(lo));
            if (n >= hi) return Json::Int64(bits == 64 ? INT64_MAX : static_cast<int64_t>(hi) - 1);
            return Json::Int64(n);
        }
        if (n < 0) return Json::UInt64(0);
        if (n >= hi) return Json::UInt64(bits == 64 ? UINT64_MAX : static_cast<uint64_t>(hi) - 1);
        return Json::UInt64(n);
    }
    if (type == "float" || type == "double") return number(v);
    throw Reject("datatype " + type + " cannot be set");
}

bool same(const Json::Value& a, const Json::Value& b) {
    return a.isNumeric() && b.isNumeric() ? a.asDouble() == b.asDouble() : a == b;
}

void check_allowed(const Leaf& leaf, const Json::Value& v) {
    if (!leaf.allowed.isArray() || leaf.allowed.empty()) return;
    for (const auto& a : leaf.allowed) if (same(a, v)) return;
    throw Reject("not among the allowed values " + dump(leaf.allowed));
}
}  // namespace

std::string dump(const Json::Value& v) {
    static const Json::StreamWriterBuilder writer = [] {
        Json::StreamWriterBuilder b;
        b["indentation"] = "";
        b["precision"] = 17;
        return b;
    }();
    return Json::writeString(writer, v);
}

Json::Value coerce(const Leaf& leaf, const Json::Value& given, bool& clamped) {
    clamped = false;
    if (given.isNull()) return given;
    const auto& type = leaf.datatype;
    if (type.size() > 2 && type.compare(type.size() - 2, 2, "[]") == 0) {
        Json::Value v = given;
        if (v.isString()) {  // JSON, else a list with commas
            std::istringstream in(given.asString());
            Json::CharReaderBuilder reader;
            reader["failIfExtra"] = true;
            std::string errors;
            if (!Json::parseFromStream(reader, in, &v, &errors)) {
                v = Json::Value(Json::arrayValue);
                std::istringstream items(given.asString());
                for (std::string item; std::getline(items, item, ',');)
                    if (!trimmed(item).empty()) v.append(trimmed(item));
            }
        }
        if (!v.isArray()) throw Reject("not an array: " + dump(v));
        Json::Value out(Json::arrayValue);
        for (const auto& x : v) out.append(scalar(type.substr(0, type.size() - 2), x, clamped));
        for (const auto& x : out) check_allowed(leaf, x);
        return out;
    }
    Json::Value v = scalar(type, given, clamped);
    if (type != "boolean" && type != "string") {
        bool whole = type != "float" && type != "double";
        auto bound = [&](const Json::Value& to) {
            v = !whole ? Json::Value(to.asDouble()) : v.isInt64() ? Json::Value(to.asInt64()) : Json::Value(to.asUInt64());
            clamped = true;
        };
        if (!leaf.min.isNull() && v.asDouble() < leaf.min.asDouble()) bound(leaf.min);
        if (!leaf.max.isNull() && v.asDouble() > leaf.max.asDouble()) bound(leaf.max);
    }
    check_allowed(leaf, v);
    return v;
}
