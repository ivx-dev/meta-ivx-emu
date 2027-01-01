// SPDX-License-Identifier: MIT
// The KUKSA Databroker as ivx-flexgw-sim uses it: a provider with its own token.
#pragma once
#include <grpcpp/grpcpp.h>

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <vector>

#include "kuksa/val/v2/val.grpc.pb.h"
#include "values.h"

std::string sha256(const std::string& data);
bool read_file(const std::string& path, std::string& out);
void log(const std::string& text);

// One connection with the catalog read on it; never changed once made.
struct Connection {
    std::shared_ptr<grpc::Channel> channel;
    std::unique_ptr<kuksa::val::v2::VAL::Stub> stub;
    std::map<std::string, Leaf> leaves;
    std::map<int, std::string> by_id;
    std::string sha, version;
};

class Broker {
public:
    Broker(std::string addr, std::string ca, std::string server_name, const std::string& token);
    bool connect();                             // main thread; tries at most once a second
    std::shared_ptr<const Connection> now() const;   // null while not connected
    std::shared_ptr<const Connection> last() const;  // the last catalog known, never null
    void drop(const std::string& why);
    std::string error() const;
    void authorize(grpc::ClientContext& context) const;
    // All of them in one call: a reader of several gets them in one message. In `bad` the reason of each that was refused.
    grpc::Status publish(const Connection& c, const Json::Value& values, std::map<std::string, std::string>& bad) const;
    // Those of the paths that are published while it listens so long; whoever asks says nothing himself meanwhile.
    std::set<std::string> heard(const Connection& c, const std::vector<std::string>& paths, int ms) const;
    // What it holds of these paths, null where it has no value. Thrown: why it does not say.
    Json::Value read(const Connection& c, const std::vector<std::string>& paths) const;
    const std::string addr;

private:
    std::string ca_, server_name_, token_;
    mutable std::mutex mutex_;
    std::shared_ptr<const Connection> now_, last_ = std::make_shared<Connection>();
    std::string error_;
    std::chrono::steady_clock::time_point last_try_{};
};

// Requests the HMI made, from the two threads below to the main loop.
class Events {
public:
    void put(Json::Value values);
    bool get(Json::Value& values);
    bool empty() const;

private:
    mutable std::mutex mutex_;
    std::deque<Json::Value> queue_;
};

// The provider of the actuators nobody else provides: claims them, answers every request.
class Actuation {
public:
    Actuation(Broker& broker, Events& events, bool want) : broker_(broker), events_(events), want_(want) {}
    void run();
    void set_wanted(bool on);
    void wake();
    Json::Value state() const;  // provide, claimed, others, error

private:
    grpc::Status serve(const Connection& c);
    void wait(int ms);
    Broker& broker_;
    Events& events_;
    mutable std::mutex mutex_;
    std::condition_variable changed_;
    bool want_, wake_ = false;
    size_t claimed_ = 0;
    std::set<std::string> others_;
    int conflicts_ = 0;
    std::string error_;
    grpc::ClientContext* call_ = nullptr;
};

// Actuator targets written through the KUKSA v1 API (Set of actuator_target, as AGL's Qt apps do).
// The Databroker tells v1 subscribers about those; they never reach a v2 provider. Claims nothing.
class V1Targets {
public:
    V1Targets(Broker& broker, Events& events) : broker_(broker), events_(events) {}
    void run();

private:
    Broker& broker_;
    Events& events_;
    std::map<std::string, Json::Value> seen_;
};

// What the Databroker tells a reader, for tests: a line of JSON {PATH: VALUE or null} for every update, until it ends.
grpc::Status watch(Broker& broker, const std::vector<std::string>& paths);

#ifndef IVX_PROBE
// An HMI's request, for tests: api v1 sets an actuator's target, v2 actuates it at its provider.
grpc::Status request(Broker& broker, const std::string& api, const std::string& path, const Json::Value& value);
#endif
