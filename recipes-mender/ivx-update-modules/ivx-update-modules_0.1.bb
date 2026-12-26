SUMMARY = "Mender's update module for IVX: a bundle of the application with its plugins"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
SRC_URI = "file://ivx-bundle file://ivx-bundle-resume.service file://Sync_Enter_10_parked file://mender-inventory-ivx file://vehicle-domains"
S = "${UNPACKDIR}"
inherit allarch systemd
SYSTEMD_SERVICE:${PN} = "ivx-bundle-resume.service"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${datadir}/mender/modules/v3 ${D}${sysconfdir}/mender/scripts
    install -m 0755 ${S}/ivx-bundle ${D}${datadir}/mender/modules/v3/
    install -D -m 0644 ${S}/ivx-bundle-resume.service ${D}${systemd_system_unitdir}/ivx-bundle-resume.service
    install -m 0755 ${S}/Sync_Enter_10_parked ${D}${sysconfdir}/mender/scripts/
    install -D -m 0755 ${S}/mender-inventory-ivx ${D}${datadir}/mender/inventory/mender-inventory-ivx
    install -D -m 0644 ${S}/vehicle-domains ${D}${datadir}/ivx/vehicle-domains
    echo 3 > ${D}${sysconfdir}/mender/scripts/version       # the scripts' format, which Mender asks for
}
# Whose each domain of the vehicle is: of the bundle, so that a new plugin can bring a new one.
PACKAGES =+ "ivx-vehicle-domains"
SUMMARY:ivx-vehicle-domains = "Whose each domain of the vehicle's signals is"
FILES:ivx-vehicle-domains = "${datadir}/ivx/vehicle-domains"
FILES:${PN} = "${datadir}/mender/modules/v3 ${datadir}/mender/inventory ${sysconfdir}/mender/scripts ${systemd_system_unitdir}"
# rpm2cpio | cpio reads a package's scope file, openssl signs its token; theia-state says whether the car is parked
# mender-artifact checks and opens one plugin's artifact and the marketplace's listing; flock: one change at a time
RDEPENDS:${PN} = "rpm mender-update mender-artifact util-linux-flock findutils cpio openssl-bin theia-services"
# an image with nothing of the application gets it with its first bundle
RRECOMMENDS:${PN} = "ivx-vehicle-domains"
