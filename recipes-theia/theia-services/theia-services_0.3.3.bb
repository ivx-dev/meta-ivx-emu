SUMMARY = "Theia ARA platform services (com, per, sm, ucm, vucm, log, crypto, diag, ...)"
DESCRIPTION = "The function cluster binaries the supervisor runs. com and per \
link the image's grpc, protobuf and etcd-cpp-apiv3 (shared base-OS libraries)."

require recipes-theia/theia-dist.inc
require recipes-theia/theia-user.inc

# The libraries the binaries link (the image's own), so their shlib providers
# become the package's runtime dependencies.
DEPENDS = "theia-runtime grpc protobuf abseil-cpp etcd-cpp-apiv3 nftables openssl"

do_install() {
    install -d ${D}/opt/theia/bin
    install -m 0755 ${S}/opt/theia/bin/* ${D}/opt/theia/bin/
    chown -R theia:theia ${D}/opt/theia
}

FILES:${PN} = "/opt/theia/bin"
DIRFILES = "1"
RDEPENDS:${PN} += "theia-runtime"
