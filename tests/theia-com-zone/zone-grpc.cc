// com's file mode (services/com/impl/com_tls.hpp, make_server_creds mode 2), alone: the key file's bytes and the
// certificate's go to grpc::SslServerCredentials, client certificates required and verified against the CA. And a
// gRPC client that connects with its own certificate. Built against the image's grpc and OpenSSL.
//
//     zone-grpc server KEY CERT CA          prints "LISTENING <port>", serves until it is killed; "NO SERVER" and 1 if it cannot
//     zone-grpc client PORT CA CERT KEY     "READY" and 0 when the TLS handshake is done within 10 s, else "NOT READY" and 1
#include <grpcpp/generic/callback_generic_service.h>
#include <grpcpp/grpcpp.h>
#include <grpcpp/security/credentials.h>
#include <grpcpp/security/server_credentials.h>

#include <chrono>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>

static std::string slurp(const char* path) {
    std::ifstream f(path, std::ios::binary);
    std::stringstream s;
    s << f.rdbuf();
    return s.str();
}

int main(int argc, char** argv) {
    if (argc == 5 && std::string(argv[1]) == "server") {
        const std::string key = slurp(argv[2]), cert = slurp(argv[3]), ca = slurp(argv[4]);
        if (key.empty() || cert.empty() || ca.empty()) {
            std::puts("UNREADABLE");
            return 1;
        }
        grpc::SslServerCredentialsOptions opts(GRPC_SSL_REQUEST_AND_REQUIRE_CLIENT_CERTIFICATE_AND_VERIFY);
        opts.pem_root_certs = ca;
        opts.pem_key_cert_pairs.push_back({key, cert});
        grpc::ServerBuilder b;
        grpc::CallbackGenericService any;       // a server needs a service: this one answers every call UNIMPLEMENTED
        b.RegisterCallbackGenericService(&any);
        int port = 0;
        b.AddListeningPort("127.0.0.1:0", grpc::SslServerCredentials(opts), &port);
        std::unique_ptr<grpc::Server> s = b.BuildAndStart();
        if (!s || port == 0) {
            std::puts("NO SERVER");
            std::fflush(stdout);
            return 1;
        }
        std::printf("LISTENING %d\n", port);
        std::fflush(stdout);
        s->Wait();
        return 0;
    }
    if (argc == 6 && std::string(argv[1]) == "client") {
        grpc::SslCredentialsOptions opts;
        opts.pem_root_certs = slurp(argv[3]);
        opts.pem_cert_chain = slurp(argv[4]);
        opts.pem_private_key = slurp(argv[5]);
        grpc::ChannelArguments args;
        // reached by its address, a board is checked as the vault names every board of the fleet (certs.py: rig.fleet.theia)
        args.SetSslTargetNameOverride("rig.fleet.theia");
        auto ch = grpc::CreateCustomChannel(std::string("127.0.0.1:") + argv[2], grpc::SslCredentials(opts), args);
        const bool ready = ch->WaitForConnected(std::chrono::system_clock::now() + std::chrono::seconds(10));
        std::puts(ready ? "READY" : "NOT READY");
        return ready ? 0 : 1;
    }
    std::fputs("usage: zone-grpc server KEY CERT CA | client PORT CA CERT KEY\n", stderr);
    return 2;
}
