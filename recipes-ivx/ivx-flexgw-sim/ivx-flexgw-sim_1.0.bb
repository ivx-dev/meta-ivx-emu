SUMMARY = "IVX emulator: the FlexRay gateway's stand-in"
DESCRIPTION = "Emulator image only (never the car). Takes signal values from the emulator's \
control service over the virtio-serial port org.ivx.flexgw.0 and puts them on the KUKSA \
mapper's CAN bus (can0) as the frames of the deployed DBC, where the image's own \
kuksa-can-provider maps them to VSS in the Databroker."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
SRC_URI = "file://ivx-flexgw-sim file://ivx-flexgw-sim.service"
S = "${UNPACKDIR}"
inherit allarch systemd
SYSTEMD_SERVICE:${PN} = "ivx-flexgw-sim.service"
do_install() {
    install -D -m0755 ${UNPACKDIR}/ivx-flexgw-sim ${D}${bindir}/ivx-flexgw-sim
    install -D -m0644 ${UNPACKDIR}/ivx-flexgw-sim.service ${D}${systemd_system_unitdir}/ivx-flexgw-sim.service
}
RDEPENDS:${PN} = "python3-core python3-json python3-can python3-cantools kuksa-can-provider can-dev-helper"
