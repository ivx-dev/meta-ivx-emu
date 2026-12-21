SUMMARY = "Checks that Nina's panel.v1 (fsttm-live api/panel/v1) works from QML with QtGrpc"
DESCRIPTION = "Builds panel.proto with qt_add_protobuf/qt_add_grpc (QML) and runs a QML probe: \
a Repeater over Act.args building the plugin_call body, ScreenWrite.guests written from QML, \
and the generated QML gRPC client type. Run: QT_QPA_PLATFORM=offscreen ivx-qml-grpc-check; \
over the network: ivx-qml-grpc-check --net 10.0.2.2:8771 [--rounds N]"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

# panel.proto: fsttm-live origin/panel/grpc 35f0b4d, api/panel/v1/panel.proto, unchanged.
SRC_URI = "file://CMakeLists.txt file://main.cpp file://probe.h file://netcheck.h file://Main.qml file://panel.proto"
S = "${UNPACKDIR}"

inherit qt6-cmake

DEPENDS = "qtbase qtdeclarative qtgrpc qtgrpc-native protobuf protobuf-native"
RDEPENDS:${PN} = "qtgrpc-qmlplugins qtdeclarative-qmlplugins"
