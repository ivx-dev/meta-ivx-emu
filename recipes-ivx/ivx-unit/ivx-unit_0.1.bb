SUMMARY = "The unit's own identity at its first start, from a pack on the boot partition"
DESCRIPTION = "One image serves every unit: a unit's device id, its key and certificate for \
Theia and the server's address come in a pack that is taken in once and then removed. Without a pack nothing changes."
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
SRC_URI = "file://ivx-unit file://ivx-unit.service file://mender-device-identity file://10-ivx-login.conf"
S = "${UNPACKDIR}"
inherit allarch systemd
SYSTEMD_SERVICE:${PN} = "ivx-unit.service"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -D -m 0755 ${S}/ivx-unit ${D}${libexecdir}/ivx/ivx-unit
    install -D -m 0755 ${S}/mender-device-identity ${D}${libexecdir}/ivx/mender-device-identity
    install -D -m 0644 ${S}/ivx-unit.service ${D}${systemd_system_unitdir}/ivx-unit.service
    install -D -m 0644 ${S}/10-ivx-login.conf ${D}${sysconfdir}/ssh/sshd_config.d/10-ivx-login.conf
}
# Mender's package has a script of the same name in the one place where its client looks: ours takes its place in the image.
pkg_postinst:${PN}() {
    install -m 0755 $D${libexecdir}/ivx/mender-device-identity $D${datadir}/mender/identity/mender-device-identity
}
FILES:${PN} = "${sysconfdir}/ssh/sshd_config.d ${libexecdir}/ivx ${systemd_system_unitdir}"
RDEPENDS:${PN} = "mender-auth theia-rig tar ca-certificates"
