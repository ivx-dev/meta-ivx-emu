# The emulator image's build settings, on top of what aglsetup.sh generates.
# ivx's scripts/build-image includes this file: require conf/ivx-emu.inc
# Nothing else is written into local.conf by hand. THEIA_DIST is the build
# machine's and is set by the script.

# SDK for building tools and Theia against this image: dev packages only, protoc
# and grpc_cpp_plugin for the host, no Flutter.
SDKIMAGE_FEATURES = "dev-pkgs"
TOOLCHAIN_HOST_TASK:remove = "nativesdk-flutter-sdk"
TOOLCHAIN_HOST_TASK:append = " nativesdk-protobuf-compiler nativesdk-grpc-compiler"
TOOLCHAIN_TARGET_TASK:append = " grpc-dev protobuf-dev abseil-cpp-dev openssl-dev c-ares-dev re2-dev zlib-dev nftables-dev nanopb-dev"

# The panel's geometry (meta-ivx, weston-ini-conf). The kernel mode (video=Virtual-1:1280x400@60)
# and the virtio-gpu size are set from the same numbers by the emulator (ivxemu.vm.VmConfig).
# The slice stays empty: agl-compositor refuses an activation area equal to the output.
IVX_DISPLAY_OUTPUT = "Virtual-1"
IVX_DISPLAY_MODE = "1280x400@60"

# Room for software packages installed after the factory image (KB).
IMAGE_ROOTFS_EXTRA_SPACE = "1048576"

require conf/ivx-emu-mender.inc
