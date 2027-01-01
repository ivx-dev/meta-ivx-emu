// SPDX-License-Identifier: MIT
#include "broker.h"

#include <google/protobuf/util/time_util.h>
#include <openssl/evp.h>

#include <algorithm>
#include <cctype>
#include <fstream>
#include <iostream>
#include <regex>
#include <sstream>
#include <thread>

#include "kuksa/val/v1/val.grpc.pb.h"

namespace v1 = kuksa::val::v1;
namespace v2 = kuksa::val::v2;
using namespace std::chrono_literals;

namespace {
template <class A>
Json::Value list(const A& a) {
    Json::Value out(Json::arrayValue);
    for (const auto& x : a.values()) out.append(Json::Value(x));
    return out;
}

Json::Value integer(int64_t v) { return Json::Value(Json::Int64(v)); }
Json::Value integer(uint64_t v) { return Json::Value(Json::UInt64(v)); }

template <class A>
Json::Value list64(const A& a) {
    Json::Value out(Json::arrayValue);
    for (auto x : a.values()) out.append(integer(x));
    return out;
}

// A v2 Value or a v1 Datapoint: the same fields. Null when empty.
template <class V>
Json::Value from_value(const V& v) {
    if (v.has_string()) return v.string();
    if (v.has_bool_()) return v.bool_();
    if (v.has_int32()) return v.int32();
    if (v.has_int64()) return integer(static_cast<int64_t>(v.int64()));
    if (v.has_uint32()) return v.uint32();
    if (v.has_uint64()) return integer(static_cast<uint64_t>(v.uint64()));
    if (v.has_float_()) return static_cast<double>(v.float_());
    if (v.has_double_()) return v.double_();
    if (v.has_string_array()) return list(v.string_array());
    if (v.has_bool_array()) return list(v.bool_array());
    if (v.has_int32_array()) return list(v.int32_array());
    if (v.has_int64_array()) return list64(v.int64_array());
    if (v.has_uint32_array()) return list(v.uint32_array());
    if (v.has_uint64_array()) return list64(v.uint64_array());
    if (v.has_float_array()) return list(v.float_array());
    if (v.has_double_array()) return list(v.double_array());
    return Json::Value();
}

template <class V>
void to_value(const std::string& type, const Json::Value& j, V* v) {
    if (type == "string") v->set_string(j.asString());
    else if (type == "boolean") v->set_bool_(j.asBool());
    else if (type == "int8" || type == "int16" || type == "int32") v->set_int32(j.asInt());
    else if (type == "int64") v->set_int64(j.asInt64());
    else if (type == "uint8" || type == "uint16" || type == "uint32") v->set_uint32(j.asUInt());
    else if (type == "uint64") v->set_uint64(j.asUInt64());
    else if (type == "float") v->set_float_(j.asFloat());
    else if (type == "double") v->set_double_(j.asDouble());
    else if (type == "string[]") { auto a = v->mutable_string_array(); for (auto& x : j) a->add_values(x.asString()); }
    else if (type == "boolean[]") { auto a = v->mutable_bool_array(); for (auto& x : j) a->add_values(x.asBool()); }
    else if (type == "int8[]" || type == "int16[]" || type == "int32[]") { auto a = v->mutable_int32_array(); for (auto& x : j) a->add_values(x.asInt()); }
    else if (type == "int64[]") { auto a = v->mutable_int64_array(); for (auto& x : j) a->add_values(x.asInt64()); }
    else if (type == "uint8[]" || type == "uint16[]" || type == "uint32[]") { auto a = v->mutable_uint32_array(); for (auto& x : j) a->add_values(x.asUInt()); }
    else if (type == "uint64[]") { auto a = v->mutable_uint64_array(); for (auto& x : j) a->add_values(x.asUInt64()); }
    else if (type == "float[]") { auto a = v->mutable_float_array(); for (auto& x : j) a->add_values(x.asFloat()); }
    else if (type == "double[]") { auto a = v->mutable_double_array(); for (auto& x : j) a->add_values(x.asDouble()); }
}

// DATA_TYPE_UINT8_ARRAY -> uint8[], ENTRY_TYPE_ACTUATOR -> actuator
std::string short_name(std::string name, const std::string& prefix) {
    if (name.compare(0, prefix.size(), prefix) == 0) name.erase(0, prefix.size());
    std::transform(name.begin(), name.end(), name.begin(), [](unsigned char c) { return std::tolower(c); });
    const std::string array = "_array";
    if (name.size() > array.size() && name.compare(name.size() - array.size(), array.size(), array) == 0)
        name.replace(name.size() - array.size(), array.size(), "[]");
    return name;
}

std::string why(const grpc::Status& s) {
    return s.error_message().empty() ? "gRPC status " + std::to_string(s.error_code()) : s.error_message();
}

void deadline(grpc::ClientContext& context, int seconds) {
    context.set_deadline(std::chrono::system_clock::now() + std::chrono::seconds(seconds));
}
}  // namespace

std::string sha256(const std::string& data) {
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int size = 0;
    EVP_Digest(data.data(), data.size(), digest, &size, EVP_sha256(), nullptr);
    std::string out;
    for (unsigned int i = 0; i < size; i++) {
        char hex[3];
        snprintf(hex, sizeof hex, "%02x", digest[i]);
        out += hex;
    }
    return out;
}

bool read_file(const std::string& path, std::string& out) {
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    std::ostringstream text;
    text << in.rdbuf();
    out = text.str();
    return true;
}

// ---- Broker

Broker::Broker(std::string address, std::string ca, std::string server_name, const std::string& token)
    : addr(std::move(address)), ca_(std::move(ca)), server_name_(std::move(server_name)) {
    if (!token.empty() && read_file(token, token_)) token_.erase(token_.find_last_not_of(" \t\r\n") + 1);
}

void Broker::authorize(grpc::ClientContext& context) const {
    if (!token_.empty()) context.AddMetadata("authorization", "Bearer " + token_);
}

std::shared_ptr<const Connection> Broker::now() const { std::lock_guard l(mutex_); return now_; }
std::shared_ptr<const Connection> Broker::last() const { std::lock_guard l(mutex_); return last_; }
std::string Broker::error() const { std::lock_guard l(mutex_); return error_; }

void Broker::drop(const std::string& reason) {
    log("Databroker: " + reason);
    std::lock_guard l(mutex_);
    error_ = reason;
    now_.reset();
}

bool Broker::connect() {
    if (now()) return true;
    auto t = std::chrono::steady_clock::now();
    if (last_try_.time_since_epoch().count() && t - last_try_ < 1s) return false;
    last_try_ = t;
    auto failed = [this](const std::string& reason) {
        std::lock_guard l(mutex_);
        error_ = reason;
        return false;
    };
    auto c = std::make_shared<Connection>();
    grpc::ChannelArguments args;
    args.SetMaxReceiveMessageSize(64 << 20);
    // A channel of its own each time: a failed one must not hand on its back-off.
    args.SetInt(GRPC_ARG_USE_LOCAL_SUBCHANNEL_POOL, 1);
    std::shared_ptr<grpc::ChannelCredentials> credentials = grpc::InsecureChannelCredentials();
    if (!ca_.empty()) {
        grpc::SslCredentialsOptions ssl;
        if (!read_file(ca_, ssl.pem_root_certs)) return failed("cannot read " + ca_);
        credentials = grpc::SslCredentials(ssl);
        args.SetSslTargetNameOverride(server_name_);
    }
    c->channel = grpc::CreateCustomChannel(addr, credentials, args);
    c->stub = v2::VAL::NewStub(c->channel);
    {
        grpc::ClientContext context;
        authorize(context);
        deadline(context, 3);
        v2::GetServerInfoResponse info;
        auto s = c->stub->GetServerInfo(&context, v2::GetServerInfoRequest(), &info);
        if (!s.ok()) return failed(why(s));
        c->version = info.name() + " " + info.version();
    }
    grpc::ClientContext context;
    authorize(context);
    deadline(context, 10);
    v2::ListMetadataRequest ask;
    ask.set_root("Vehicle");
    v2::ListMetadataResponse r;
    auto s = c->stub->ListMetadata(&context, ask, &r);
    if (!s.ok()) return failed(why(s));
    for (const auto& m : r.metadata()) {
        Leaf leaf;
        leaf.path = m.path();
        leaf.id = m.id();
        leaf.type = short_name(v2::EntryType_Name(m.entry_type()), "ENTRY_TYPE_");
        leaf.datatype = short_name(v2::DataType_Name(m.data_type()), "DATA_TYPE_");
        leaf.unit = m.unit();
        leaf.description = m.description();
        if (leaf.datatype.compare(0, 7, "boolean") != 0) {
            if (m.has_min()) leaf.min = from_value(m.min());
            if (m.has_max()) leaf.max = from_value(m.max());
        }
        if (m.has_allowed_values()) leaf.allowed = from_value(m.allowed_values());
        c->by_id[leaf.id] = leaf.path;
        c->leaves[leaf.path] = leaf;
    }
    std::string all;
    for (const auto& [path, leaf] : c->leaves)
        all += (all.empty() ? "" : "\n") + path + " " + leaf.type + " " + leaf.datatype;
    c->sha = sha256(all);
    log("Databroker " + addr + ": " + c->version + ", " + std::to_string(c->leaves.size()) + " VSS leaves");
    std::lock_guard l(mutex_);
    now_ = last_ = c;
    error_.clear();
    return true;
}

grpc::Status Broker::publish(const Connection& c, const Json::Value& values, std::map<std::string, std::string>& bad) const {
    grpc::ClientContext context;
    authorize(context);
    deadline(context, 2);
    v1::SetRequest ask;  // v2 has no such call that answers for each signal
    const auto now = google::protobuf::util::TimeUtil::GetCurrentTime();
    for (const auto& path : values.getMemberNames()) {
        auto u = ask.add_updates();
        u->mutable_entry()->set_path(path);
        u->add_fields(v1::FIELD_VALUE);
        // A data point without a value: the signal is lost, and its readers are told so.
        auto point = u->mutable_entry()->mutable_value();
        if (!values[path].isNull()) to_value(c.leaves.at(path).datatype, values[path], point);
        *point->mutable_timestamp() = now;
    }
    v1::SetResponse r;
    const auto s = v1::VAL::NewStub(c.channel)->Set(&context, ask, &r);
    for (const auto& e : r.errors()) bad[e.path()] = e.error().message().empty() ? e.error().reason() : e.error().message();
    if (s.ok() && bad.empty() && r.has_error() && r.error().code() >= 300)
        for (const auto& path : values.getMemberNames()) bad[path] = r.error().message();
    return s;
}

std::set<std::string> Broker::heard(const Connection& c, const std::vector<std::string>& paths, int ms) const {
    grpc::ClientContext context;
    authorize(context);
    context.set_deadline(std::chrono::system_clock::now() + std::chrono::milliseconds(ms));
    v2::SubscribeRequest ask;
    for (const auto& path : paths) ask.add_signal_paths(path);
    ask.set_buffer_size(100);
    auto stream = c.stub->Subscribe(&context, ask);
    v2::SubscribeResponse r;
    std::set<std::string> out;
    for (bool first = true; stream->Read(&r); first = false)  // the first is what the Databroker has, from whenever
        if (!first) for (const auto& [path, point] : r.entries()) out.insert(path);
    auto s = stream->Finish();
    if (s.error_code() != grpc::StatusCode::DEADLINE_EXCEEDED) throw std::runtime_error("Databroker: " + why(s));
    return out;
}

Json::Value Broker::read(const Connection& c, const std::vector<std::string>& paths) const {
    grpc::ClientContext context;
    authorize(context);
    deadline(context, 1);
    v2::GetValuesRequest ask;
    std::vector<std::string> asked;
    Json::Value out(Json::objectValue);
    for (const auto& path : paths) {
        out[path] = Json::Value();
        if (!c.leaves.count(path)) continue;
        ask.add_signal_ids()->set_path(path);
        asked.push_back(path);
    }
    v2::GetValuesResponse r;
    const auto s = c.stub->GetValues(&context, ask, &r);
    if (!s.ok()) throw std::runtime_error("Databroker: " + why(s));
    for (int i = 0; i < r.data_points_size() && i < int(asked.size()); i++)
        if (r.data_points(i).has_value()) out[asked[i]] = from_value(r.data_points(i).value());
    return out;
}

// ---- Events

void Events::put(Json::Value values) { std::lock_guard l(mutex_); queue_.push_back(std::move(values)); }
bool Events::empty() const { std::lock_guard l(mutex_); return queue_.empty(); }
bool Events::get(Json::Value& values) {
    std::lock_guard l(mutex_);
    if (queue_.empty()) return false;
    values = std::move(queue_.front());
    queue_.pop_front();
    return true;
}

// ---- Actuation

void Actuation::set_wanted(bool on) {
    std::lock_guard l(mutex_);
    want_ = on;
    if (!on && call_) call_->TryCancel();  // closing the stream gives the claim back
    wake_ = true;
    changed_.notify_all();
}

void Actuation::wake() { std::lock_guard l(mutex_); wake_ = true; changed_.notify_all(); }

void Actuation::wait(int ms) {
    std::unique_lock l(mutex_);
    changed_.wait_for(l, std::chrono::milliseconds(ms), [this] { return wake_; });
    wake_ = false;
}

Json::Value Actuation::state() const {
    std::lock_guard l(mutex_);
    Json::Value out;
    out["provide"] = want_;
    out["claimed"] = Json::UInt64(claimed_);
    out["others"] = Json::Value(Json::arrayValue);
    for (const auto& p : others_) out["others"].append(p);
    out["error"] = error_;
    return out;
}

void Actuation::run() {
    static const std::regex taken(R"(already registered: \[([0-9, ]*)\])");
    for (;;) {
        auto c = broker_.now();
        bool want;
        { std::lock_guard l(mutex_); want = want_; claimed_ = 0; }
        if (!want || !c) {
            wait(1000);
            continue;
        }
        auto s = serve(*c);
        std::string reason = why(s);
        std::smatch m;
        int conflicts;
        {
            std::lock_guard l(mutex_);
            claimed_ = 0;
            if (s.ok() || !want_) reason.clear();
            else if (!std::regex_search(reason, m, taken)) error_ = reason;
            conflicts = m.empty() ? 0 : ++conflicts_;
        }
        if (conflicts > 3) {
            // Leave them to the others and claim the rest.
            std::string ids = m[1];
            std::replace(ids.begin(), ids.end(), ',', ' ');
            std::istringstream in(ids);
            size_t before, after;
            {
                std::lock_guard l(mutex_);
                before = others_.size();
                for (int id; in >> id;)
                    if (auto at = c->by_id.find(id); at != c->by_id.end()) others_.insert(at->second);
                after = others_.size();
            }
            log("actuators provided by others: " + std::to_string(after));
            if (after > before) continue;
        } else if (!conflicts && !reason.empty()) {
            log("actuation: " + reason);
        }
        // A provider that just went away (this daemon restarted) keeps its claim until the
        // Databroker's periodic cleanup: ask again a few times before leaving them to others.
        wait(2000);
    }
}

grpc::Status Actuation::serve(const Connection& c) {
    grpc::ClientContext context;
    broker_.authorize(context);
    v2::OpenProviderStreamRequest out;
    size_t count = 0, others;
    {
        std::lock_guard l(mutex_);
        if (!want_) return grpc::Status::OK;
        others = others_.size();
        for (const auto& [path, leaf] : c.leaves)
            if (leaf.type == "actuator" && !others_.count(path)) {
                out.mutable_provide_actuation_request()->add_actuator_identifiers()->set_path(path);
                count++;
            }
        call_ = &context;
    }
    auto stream = c.stub->OpenProviderStream(&context);
    stream->Write(out);
    v2::OpenProviderStreamResponse in;
    while (stream->Read(&in)) {
        if (in.has_provide_actuation_response()) {
            { std::lock_guard l(mutex_); claimed_ = count; error_.clear(); conflicts_ = 0; }
            log("providing " + std::to_string(count) + " actuators (" + std::to_string(others) + " provided by others)");
        } else if (in.has_batch_actuate_stream_request()) {
            Json::Value values(Json::objectValue);
            for (const auto& a : in.batch_actuate_stream_request().actuate_requests()) {
                const auto& id = a.signal_id();
                auto at = c.by_id.find(id.id());
                values[id.has_path() ? id.path() : at != c.by_id.end() ? at->second : std::to_string(id.id())] =
                    from_value(a.value());
                v2::OpenProviderStreamRequest answer;
                auto r = answer.mutable_batch_actuate_stream_response();
                *r->mutable_signal_id() = id;
                r->mutable_error()->set_code(v2::ERROR_CODE_OK);
                stream->Write(answer);
            }
            events_.put(std::move(values));
        }
    }
    auto s = stream->Finish();
    std::lock_guard l(mutex_);
    call_ = nullptr;
    return s;
}

// ---- V1Targets

void V1Targets::run() {
    for (;; std::this_thread::sleep_for(2s)) {
        auto c = broker_.now();
        if (!c) continue;
        auto stub = v1::VAL::NewStub(c->channel);
        grpc::ClientContext context;
        broker_.authorize(context);
        v1::SubscribeRequest ask;
        for (const auto& [path, leaf] : c->leaves) {
            if (leaf.type != "actuator") continue;
            auto e = ask.add_entries();
            e->set_path(path);
            e->set_view(v1::VIEW_TARGET_VALUE);
            e->add_fields(v1::FIELD_ACTUATOR_TARGET);
        }
        auto stream = stub->Subscribe(&context, ask);
        v1::SubscribeResponse r;
        while (stream->Read(&r)) {
            Json::Value values(Json::objectValue);
            for (const auto& u : r.updates()) {
                Json::Value v = from_value(u.entry().actuator_target());
                if (v.isNull()) continue;
                auto at = seen_.find(u.entry().path());
                if (at != seen_.end() && at->second == v) continue;
                values[u.entry().path()] = seen_[u.entry().path()] = v;
            }
            if (!values.empty()) events_.put(std::move(values));
        }
        auto s = stream->Finish();
        if (!s.ok()) log("v1 targets: " + why(s));
    }
}

// ---- a reader and a request, for tests

grpc::Status watch(Broker& broker, const std::vector<std::string>& paths) {
    if (!broker.connect()) return grpc::Status(grpc::StatusCode::UNAVAILABLE, broker.error());
    auto c = broker.now();
    grpc::ClientContext context;
    broker.authorize(context);
    v2::SubscribeRequest ask;
    for (const auto& path : paths) ask.add_signal_paths(path);
    ask.set_buffer_size(1000);
    auto stream = c->stub->Subscribe(&context, ask);
    v2::SubscribeResponse r;
    while (stream->Read(&r)) {
        Json::Value line(Json::objectValue);
        for (const auto& [path, point] : r.entries()) line[path] = point.has_value() ? from_value(point.value()) : Json::Value();
        std::cout << dump(line) << std::endl;
    }
    return stream->Finish();
}

#ifndef IVX_PROBE  // the probe says what the vehicle does, and never asks it for anything
grpc::Status request(Broker& broker, const std::string& api, const std::string& path, const Json::Value& given) {
    using grpc::Status;
    using grpc::StatusCode;
    if (!broker.connect()) return Status(StatusCode::UNAVAILABLE, broker.error());
    auto c = broker.now();
    auto leaf = c->leaves.find(path);
    if (leaf == c->leaves.end()) return Status(StatusCode::NOT_FOUND, "no signal " + path);
    bool clamped;
    Json::Value value;
    try {
        value = coerce(leaf->second, given, clamped);
    } catch (const Reject& e) {
        return Status(StatusCode::INVALID_ARGUMENT, e.what());
    }
    grpc::ClientContext context;
    broker.authorize(context);
    deadline(context, 5);
    if (api == "v2") {
        v2::ActuateRequest ask;
        ask.mutable_signal_id()->set_path(path);
        to_value(leaf->second.datatype, value, ask.mutable_value());
        v2::ActuateResponse r;
        return c->stub->Actuate(&context, ask, &r);
    }
    v1::SetRequest ask;
    auto u = ask.add_updates();
    u->mutable_entry()->set_path(path);
    to_value(leaf->second.datatype, value, u->mutable_entry()->mutable_actuator_target());
    u->add_fields(v1::FIELD_ACTUATOR_TARGET);
    v1::SetResponse r;
    auto s = v1::VAL::NewStub(c->channel)->Set(&context, ask, &r);
    if (s.ok() && r.errors_size()) return Status(StatusCode::INVALID_ARGUMENT, r.errors(0).error().message());
    if (s.ok() && r.has_error() && r.error().code()) return Status(StatusCode::INVALID_ARGUMENT, r.error().message());
    return s;
}
#endif
