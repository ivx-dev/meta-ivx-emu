# The emulator is x86-64: the same etcd release, its amd64 archive.
SRC_URI:remove = "https://github.com/etcd-io/etcd/releases/download/v${PV}/etcd-v${PV}-linux-arm64.tar.gz"
SRC_URI:prepend = "https://github.com/etcd-io/etcd/releases/download/v${PV}/etcd-v${PV}-linux-amd64.tar.gz "
SRC_URI[sha256sum] = "0efac60d0d5546b1745a52856fd7d3317b1485a2b5f4abbed0f45a2d39cd8974"
S = "${UNPACKDIR}/etcd-v${PV}-linux-amd64"
COMPATIBLE_HOST = "x86_64.*-linux"
