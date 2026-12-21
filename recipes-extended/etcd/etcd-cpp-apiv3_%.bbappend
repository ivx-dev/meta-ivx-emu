# etcd-cpp-apiv3 0.15.4 declares cmake_minimum_required(VERSION < 3.5), which
# the release's CMake 4 refuses ("Compatibility with CMake < 3.5 has been
# removed"). Configure it with the 3.5 policy floor, as CMake itself suggests.
# Belongs in meta-ivx's etcd-cpp-apiv3 bbappend (reported to ivx).
EXTRA_OECMAKE += "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"
