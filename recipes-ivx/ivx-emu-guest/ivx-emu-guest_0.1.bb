SUMMARY = "IVX emulator: guest-side settings the emulator's control service relies on"
DESCRIPTION = "Emulator image only (never the car): compositor capture for screenshots; \
the development Mender server on the host (QEMU user net 10.0.2.2) as docker.mender.io; \
the KUKSA Databroker also on the guest's NIC for the emulator's VSS readback (QEMU forward, \
host 127.0.0.1 only; TLS and JWT unchanged)."
PR = "r1"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
SRC_URI = "file://ivx-emu-capture.conf file://ivx-emu-databroker.conf"
S = "${UNPACKDIR}"
inherit allarch
do_install() {
    install -D -m0644 ${UNPACKDIR}/ivx-emu-capture.conf \
        ${D}${systemd_system_unitdir}/agl-compositor.service.d/ivx-emu-capture.conf
    install -D -m0644 ${UNPACKDIR}/ivx-emu-databroker.conf \
        ${D}${systemd_system_unitdir}/kuksa-databroker.service.d/ivx-emu-databroker.conf
}
# The pictures of the screen alone, for a board of the lab: it has neither the emulator's ports nor its update server.
PACKAGES =+ "ivx-emu-capture"
FILES:ivx-emu-capture = "${systemd_system_unitdir}/agl-compositor.service.d"
RDEPENDS:ivx-emu-capture = "agl-compositor"
FILES:${PN} = "${systemd_system_unitdir}/kuksa-databroker.service.d"
RDEPENDS:${PN} = "ivx-emu-capture"

# docker.mender.io is the local development Mender server's vhost, on the host.
pkg_postinst:${PN}() {
    grep -q 'docker.mender.io' $D${sysconfdir}/hosts || \
        echo "10.0.2.2 docker.mender.io s3.docker.mender.io" >> $D${sysconfdir}/hosts
}
RDEPENDS:${PN} += "netbase"
