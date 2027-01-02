# The emulator has no vehicle: a stand-in answers in its place (ivx-hmi vehicle/README.md) and says that it is one.
# In this layer only, so that no car's image has them.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
# The seats and the cabin's air are the emulator's Databroker's (ivx-flexgw-sim publishes them); the stand-in reads the seats with a token
# of its own, made with the image. The climate is its own plugin (ivx-plugin-hvac), which brings its rights itself.
SRC_URI += "file://vehicle-standin file://ivx-vehicle-standin.scope file://ivx-dials-standin.service file://70-ivx-fingers.rules file://heard-from-standin.conf file://page.yaml file://pages-address.conf file://projection.conf file://tree.d"
DEPENDS += "grpc grpc-native protobuf protobuf-native"
EXTRA_OECMAKE += "-DIVX_VEHICLE_STANDIN=ON -DIVX_VEHICLE_BROKER=ON"
IVX_DIALS_MADE_UP = "${@bb.utils.contains('PACKAGECONFIG', 'dials', '', 'ivx-dials-standin', d)}"
# Six keys in place of the dials, but where the real ones are on USB (PACKAGECONFIG dials): the two have one address.
EXTRA_OECMAKE += "-DIVX_DIALS_STANDIN=${@bb.utils.contains('PACKAGECONFIG', 'dials', 'OFF', 'ON', d)}"
# The left pane under its rules, and Nina's word for the screen. In the emulator first; this line undoes them
# (and ivx-plugin-screen in theia-rig).
PACKAGECONFIG:append = " pane screen"
# The plugins whose panels are pages (ivx-hmi ivi-core/web). Its CMake takes the engine where it finds it and says
# nothing where it does not: here it must be there.
DEPENDS += "qtwebengine"
RDEPENDS:ivx-system-ui += "qtwebengine-prebuilt openvirtualkeyboard"
# projection.conf names a group of the base: a bundle with this shell does not go into a base without it.
RDEPENDS:ivx-system-ui += "ivx-service-users (>= 0.2)"
FILES:ivx-system-ui += "${sysconfdir}/ivx/services.d/page.yaml ${systemd_system_unitdir}/ivx-system-ui.service.d"
do_configure:append() {
    grep -q '^Qt6WebEngineQuick_DIR:PATH=/' ${B}/CMakeCache.txt || bbfatal "Qt WebEngine was not found: no plugin's page would be shown"
}
PACKAGES =+ "ivx-vehicle-standin ${IVX_DIALS_MADE_UP}"
SYSTEMD_PACKAGES += "${IVX_DIALS_MADE_UP}"
SUMMARY:ivx-vehicle-standin = "The Vehicle Observer's stand-in, for the emulator"
FILES:ivx-vehicle-standin = "${libexecdir}/ivx/vehicle-standin ${sysconfdir}/ivx/vehicle-standin ${sysconfdir}/ivx/vehicle/ivx-vehicle-standin.scope ${nonarch_libdir}/theia/tree.d/ivx-vehicle-standin.json"
CONFFILES:ivx-vehicle-standin = "${sysconfdir}/ivx/vehicle-standin"
SUMMARY:ivx-dials-standin = "Six keys in place of the car's two dials, for the emulator"
FILES:ivx-dials-standin = "${libexecdir}/ivx/dials-standin ${systemd_system_unitdir}/ivx-dials-standin.service \
                           ${nonarch_libdir}/udev/rules.d/70-ivx-fingers.rules"
SYSTEMD_SERVICE:ivx-dials-standin = "ivx-dials-standin.service"

FILES:ivx-audiod += "${systemd_system_unitdir}/ivx-audiod.service.d"

do_install:append() {
    install -D -m 0644 ${UNPACKDIR}/pages-address.conf ${D}${systemd_system_unitdir}/ivx-system-ui.service.d/pages-address.conf
    install -D -m 0644 ${UNPACKDIR}/projection.conf ${D}${systemd_system_unitdir}/ivx-system-ui.service.d/projection.conf
    install -D -m 0644 ${UNPACKDIR}/page.yaml ${D}${sysconfdir}/ivx/services.d/page.yaml
    install -D -m 0644 ${UNPACKDIR}/heard-from-standin.conf ${D}${systemd_system_unitdir}/ivx-audiod.service.d/heard-from-standin.conf
    install -D -m 0644 ${UNPACKDIR}/vehicle-standin ${D}${sysconfdir}/ivx/vehicle-standin
    install -D -m 0644 ${UNPACKDIR}/ivx-vehicle-standin.scope ${D}${sysconfdir}/ivx/vehicle/ivx-vehicle-standin.scope
    # The stand-ins' files of Theia's tree. Their memory: about four times what they used. A group's name is no child's name, or Theia
    # refuses the file; a group gives up alone.
    install -d ${D}${nonarch_libdir}/theia/tree.d
    install -m 0644 ${UNPACKDIR}/tree.d/*.json ${D}${nonarch_libdir}/theia/tree.d/
    if [ -n "${IVX_DIALS_MADE_UP}" ]; then
        install -D -m 0644 ${UNPACKDIR}/ivx-dials-standin.service ${D}${systemd_system_unitdir}/ivx-dials-standin.service
        install -D -m 0644 ${UNPACKDIR}/70-ivx-fingers.rules ${D}${nonarch_libdir}/udev/rules.d/70-ivx-fingers.rules
    fi
}

# The emulator is worked with a mouse: its arrow stays (ivx-hmi, system-ui/README.md). A car has none and shows none.
do_install:append() {
    printf '%s\n' "# The emulator has a mouse." "IVX_POINTER=1" >> ${D}${sysconfdir}/ivx/system-ui.env
}

# Where on the monitor the two fingers of the dials' stand-in go: the mode and the slice that the compositor has (meta-ivx,
# weston-ini-conf). Empty: the whole of 1280x400.
IVX_DISPLAY_MODE ??= ""
IVX_DISPLAY_SLICE ??= ""
do_install:append() {
    [ -n "${IVX_DIALS_MADE_UP}" ] || return 0
    sed -i '/^ExecStart=/i Environment="IVX_DIALS_STANDIN_SCREEN=${IVX_DISPLAY_MODE}" "IVX_DIALS_STANDIN_SLICE=${IVX_DISPLAY_SLICE}"' ${D}${systemd_system_unitdir}/ivx-dials-standin.service
    grep -q 'IVX_DIALS_STANDIN_SLICE=' ${D}${systemd_system_unitdir}/ivx-dials-standin.service || bbfatal "the dials' stand-in is not told of the screen"
}
