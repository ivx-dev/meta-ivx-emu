SUMMARY = "IVX emulator: guest-side settings the emulator's control service relies on"
DESCRIPTION = "Emulator image only (never the car): compositor capture for screenshots."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
SRC_URI = "file://ivx-emu-capture.conf"
S = "${UNPACKDIR}"
inherit allarch
do_install() {
    install -D -m0644 ${UNPACKDIR}/ivx-emu-capture.conf \
        ${D}${systemd_system_unitdir}/agl-compositor.service.d/ivx-emu-capture.conf
}
FILES:${PN} = "${systemd_system_unitdir}/agl-compositor.service.d"
RDEPENDS:${PN} = "agl-compositor"
