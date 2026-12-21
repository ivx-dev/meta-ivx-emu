# The emulator is x86-64: the same nina-live release, its amd64 package.
SRC_URI = "https://github.com/nina-ai-dev/nina-live/releases/download/v${PV}/nina-core_${PV}_amd64.deb;subdir=${BP}"
SRC_URI[sha256sum] = "f870da3f42722d49bc9c6d51010a0a97eaccfd978b2ad270a16c12fafcc26dc4"
COMPATIBLE_HOST = "x86_64.*-linux"
# The amd64 libsherpa-onnx-c-api.so needs libonnxruntime.so(VERS_1.27.1), which
# the package ships itself (/opt/nina/lib/libonnxruntime.so defines VERS_1.27.1);
# PRIVATE_LIBS hides that provider from the QA check, so skip file-rdeps here.
INSANE_SKIP:${PN} += "file-rdeps"
