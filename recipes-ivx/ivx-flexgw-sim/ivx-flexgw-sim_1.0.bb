SUMMARY = "IVX emulator: the FlexRay gateway's stand-in"
DESCRIPTION = "Emulator image only (never the car). Takes VSS signal values from the \
emulator's control service (virtio-serial port org.ivx.flexgw.0, or TCP with --listen) and \
publishes them into the KUKSA Databroker as a provider: the seam where the vehicle's \
FlexRay gateway and signal mapper hand over, so the whole VSS catalog can be set. Provides \
the actuators no other provider claims and reports the HMI's requests. Keeps a CAN route \
(the frames of a DBC on can0) for testing a CAN-based mapper."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
# ivx-flexgw-sim.token: a KUKSA JWT (scope "read provide actuate", sub ivx-flexgw-sim) signed
# with KUKSA's public development key (kuksa-databroker certificates/jwt/jwt.key), the key
# the AGL image's Databroker trusts. Development images only.
SRC_URI = "file://src file://ivx-flexgw-sim.service file://ivx-flexgw-sim.default \
           file://ivx-flexgw-sim.token"
S = "${UNPACKDIR}/src"
# jsoncpp is linked statically; gRPC, protobuf and libcrypto are in the image already.
# kuksa-databroker brings the interface files.
DEPENDS = "grpc grpc-native protobuf protobuf-native openssl jsoncpp kuksa-databroker"
inherit cmake pkgconfig systemd
EXTRA_OECMAKE = "-DKUKSA_PROTOS=${STAGING_INCDIR}"
SYSTEMD_SERVICE:${PN} = "ivx-flexgw-sim.service"
do_install:append() {
    install -D -m0644 ${UNPACKDIR}/ivx-flexgw-sim.service ${D}${systemd_system_unitdir}/ivx-flexgw-sim.service
    install -D -m0644 ${UNPACKDIR}/ivx-flexgw-sim.default ${D}${sysconfdir}/default/ivx-flexgw-sim
    install -D -m0600 ${UNPACKDIR}/ivx-flexgw-sim.token ${D}${sysconfdir}/ivx-flexgw-sim/ivx-flexgw-sim.token
}
CONFFILES:${PN} = "${sysconfdir}/default/ivx-flexgw-sim"
RDEPENDS:${PN} = "kuksa-certificates-agl-ca can-dev-helper"
