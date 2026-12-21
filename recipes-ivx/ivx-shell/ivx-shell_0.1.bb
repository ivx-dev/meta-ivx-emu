SUMMARY = "IVX console shell: the agl-compositor shell client of the IVX head unit"
DESCRIPTION = "Background and app activation for agl-compositor, with no geometry of its own: \
the output's mode is the display's (IVX_DISPLAY_* in weston-ini-conf)."
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

SRC_URI = "file://main.cpp file://Background.qml file://ivx-shell.qrc file://CMakeLists.txt \
           file://ivx-shell.service"
S = "${UNPACKDIR}"

inherit qt6-cmake pkgconfig systemd

DEPENDS = "qtbase qtbase-native qtdeclarative qtdeclarative-native qtwayland wayland wayland-native agl-compositor systemd"
RDEPENDS:${PN} = "qtdeclarative-qmlplugins qtwayland agl-compositor"

SYSTEMD_SERVICE:${PN} = "ivx-shell.service"

do_install:append() {
    install -D -m0644 ${UNPACKDIR}/ivx-shell.service ${D}${systemd_system_unitdir}/ivx-shell.service
}
