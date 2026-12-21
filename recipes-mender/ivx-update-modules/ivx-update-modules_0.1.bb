SUMMARY = "Mender update modules for IVX side packages (rpm)"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
SRC_URI = "file://rpm"
S = "${UNPACKDIR}"
inherit allarch
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -D -m 0755 ${S}/rpm ${D}${datadir}/mender/modules/v3/rpm
}
FILES:${PN} = "${datadir}/mender/modules/v3"
RDEPENDS:${PN} = "rpm mender-update findutils"
