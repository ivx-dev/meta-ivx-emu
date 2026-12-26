SUMMARY = "IVX emulator: the FlexRay gateway's stand-in"
DESCRIPTION = "Emulator image only (never the car). Takes VSS signal values from the \
emulator's control service (virtio-serial port org.ivx.flexgw.0, or TCP with --listen) and \
publishes them into the KUKSA Databroker as a provider: the seam where the vehicle's \
FlexRay gateway and signal mapper hand over, so the whole VSS catalog can be set. Provides \
the actuators no other provider claims and reports the HMI's requests. Keeps a CAN route \
(the frames of a DBC on can0) for testing a CAN-based mapper."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
# ivx-flexgw-sim.scope: what it may do; the image makes its token (meta-ivx, mint-vehicle-tokens).
SRC_URI = "file://src file://ivx-flexgw-sim.service file://ivx-flexgw-sim.default \
           file://ivx-flexgw-sim.scope file://ivxemu.scope file://flexgw-start.json"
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
    install -D -m0644 ${UNPACKDIR}/ivx-flexgw-sim.scope ${D}${sysconfdir}/ivx/vehicle/ivx-flexgw-sim.scope
    install -D -m0644 ${UNPACKDIR}/ivxemu.scope ${D}${sysconfdir}/ivx/vehicle/ivxemu.scope
    install -D -m0644 ${UNPACKDIR}/flexgw-start.json ${D}${sysconfdir}/ivx/flexgw-start.json
    set -- ${IVX_FLEXGW_PLACE}
    if [ $# = 3 ]; then
        sed -i "1a\\    \"Vehicle.CurrentLocation.Latitude\": $1,\n    \"Vehicle.CurrentLocation.Longitude\": $2,\n    \"Vehicle.CurrentLocation.Heading\": $3," ${D}${sysconfdir}/ivx/flexgw-start.json
    elif [ $# != 0 ]; then
        bbfatal "IVX_FLEXGW_PLACE is three numbers or nothing"
    fi
}
# Where the played car stands, "LATITUDE LONGITUDE HEADING": the building machine's own setting. Without it the car has no position.
IVX_FLEXGW_PLACE ??= ""
CONFFILES:${PN} = "${sysconfdir}/default/ivx-flexgw-sim ${sysconfdir}/ivx/flexgw-start.json"
RDEPENDS:${PN} = "kuksa-certificates-agl-ca can-dev-helper"
