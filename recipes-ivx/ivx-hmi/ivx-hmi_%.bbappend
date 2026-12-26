# The emulator has no vehicle: a stand-in answers in its place (ivx-hmi vehicle/README.md) and says that it is one. The
# weather is MET Norway's, for the place in vehicle-standin; the weather's own stand-in is there for a trial without it
# (plugins/weather/README.md: IVX_WEATHER_FROM in /usr/lib/theia/tree.d/ivx-weather.json).
# In this layer only, so that no car's image has them.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
# The seats and the cabin's air are the emulator's Databroker's (ivx-flexgw-sim publishes them); the stand-in reads the seats, the
# climate plugin the air, each with tokens of its own, made with the image.
SRC_URI += "file://vehicle-standin file://ivx-vehicle-standin.scope file://ivx-hvac.scope file://ivx-hvac-set.scope file://ivx-dials-standin.service file://70-ivx-fingers.rules file://heard-from-standin.conf file://page.yaml file://pages-address.conf file://tree.d"
DEPENDS += "grpc grpc-native protobuf protobuf-native"
EXTRA_OECMAKE += "-DIVX_VEHICLE_STANDIN=ON -DIVX_VEHICLE_BROKER=ON -DIVX_WEATHER_STANDIN=ON -DIVX_DIALS_STANDIN=ON"
IVX_HVAC_VEHICLE = "IVX_VEHICLE_BROKER=127.0.0.1:55555;IVX_VEHICLE_BROKER_CA=/etc/kuksa-val/CA.pem;IVX_VEHICLE_BROKER_NAME=localhost;\
IVX_VEHICLE_BROKER_TOKEN=/etc/ivx/vehicle/ivx-hvac.token;IVX_VEHICLE_BROKER_ACTUATE=/etc/ivx/vehicle/ivx-hvac-set.token"
EXTRA_OECMAKE += "'-DIVX_HVAC_VEHICLE=${IVX_HVAC_VEHICLE}'"
# With ivx-hmi's simple climate alone (PACKAGECONFIG climate, meta-ivx): a climate of its own brings its rights itself.
do_install[postfuncs] += "${@bb.utils.contains('PACKAGECONFIG', 'climate', 'ivx_hvac_vehicle', '', d)}"
ivx_hvac_vehicle() {
    for name in BROKER BROKER_CA BROKER_NAME BROKER_TOKEN BROKER_ACTUATE; do
        grep -q "\"IVX_VEHICLE_$name\": \"[^\"]" ${D}${nonarch_libdir}/theia/tree.d/ivx-hvac.json || bbfatal "the climate is not told IVX_VEHICLE_$name: it would know nothing of the vehicle"
    done
}
# Whom MET Norway can reach about this image's questions: without it the weather asks nobody, and CMake only warns.
EXTRA_OECMAKE += "-DIVX_WEATHER_CONTACT=https://github.com/ivx-dev/ivx-hmi"
do_install[postfuncs] += "ivx_weather_contact"
ivx_weather_contact() {
    grep -q '"IVX_WEATHER_CONTACT": "https://' ${D}${nonarch_libdir}/theia/tree.d/ivx-weather.json || bbfatal "the weather has no contact: it would ask nobody"
}
# The left pane under its rules, and Nina's word for the screen. In the emulator first; this line undoes them
# (and ivx-plugin-screen in theia-rig).
PACKAGECONFIG:append = " pane screen"
# The plugins whose panels are pages (ivx-hmi ivi-core/web). Its CMake takes the engine where it finds it and says
# nothing where it does not: here it must be there.
DEPENDS += "qtwebengine"
RDEPENDS:ivx-system-ui += "qtwebengine-prebuilt openvirtualkeyboard"
FILES:ivx-system-ui += "${sysconfdir}/ivx/services.d/page.yaml ${systemd_system_unitdir}/ivx-system-ui.service.d"
do_configure:append() {
    grep -q '^Qt6WebEngineQuick_DIR:PATH=/' ${B}/CMakeCache.txt || bbfatal "Qt WebEngine was not found: no plugin's page would be shown"
}
PACKAGES =+ "ivx-vehicle-standin ivx-weather-standin ivx-dials-standin"
SYSTEMD_PACKAGES += "ivx-dials-standin"
SUMMARY:ivx-vehicle-standin = "The Vehicle Observer's stand-in, for the emulator"
FILES:ivx-vehicle-standin = "${libexecdir}/ivx/vehicle-standin ${sysconfdir}/ivx/vehicle-standin ${sysconfdir}/ivx/vehicle/ivx-vehicle-standin.scope ${nonarch_libdir}/theia/tree.d/ivx-vehicle-standin.json"
FILES:ivx-plugin-hvac += "${sysconfdir}/ivx/vehicle/ivx-hvac.scope ${sysconfdir}/ivx/vehicle/ivx-hvac-set.scope"
CONFFILES:ivx-vehicle-standin = "${sysconfdir}/ivx/vehicle-standin"
SUMMARY:ivx-weather-standin = "The weather service's stand-in, for the emulator"
FILES:ivx-weather-standin = "${libexecdir}/ivx/weather-standin ${nonarch_libdir}/theia/tree.d/ivx-weather-standin.json"
SUMMARY:ivx-dials-standin = "Six keys in place of the car's two dials, for the emulator"
FILES:ivx-dials-standin = "${libexecdir}/ivx/dials-standin ${systemd_system_unitdir}/ivx-dials-standin.service \
                           ${nonarch_libdir}/udev/rules.d/70-ivx-fingers.rules"
SYSTEMD_SERVICE:ivx-dials-standin = "ivx-dials-standin.service"

FILES:ivx-audiod += "${systemd_system_unitdir}/ivx-audiod.service.d"

do_install:append() {
    install -D -m 0644 ${UNPACKDIR}/pages-address.conf ${D}${systemd_system_unitdir}/ivx-system-ui.service.d/pages-address.conf
    install -D -m 0644 ${UNPACKDIR}/page.yaml ${D}${sysconfdir}/ivx/services.d/page.yaml
    install -D -m 0644 ${UNPACKDIR}/heard-from-standin.conf ${D}${systemd_system_unitdir}/ivx-audiod.service.d/heard-from-standin.conf
    install -D -m 0644 ${UNPACKDIR}/vehicle-standin ${D}${sysconfdir}/ivx/vehicle-standin
    install -D -m 0644 ${UNPACKDIR}/ivx-vehicle-standin.scope ${D}${sysconfdir}/ivx/vehicle/ivx-vehicle-standin.scope
    if ${@bb.utils.contains('PACKAGECONFIG', 'climate', 'true', 'false', d)}; then
        install -m 0644 ${UNPACKDIR}/ivx-hvac.scope ${UNPACKDIR}/ivx-hvac-set.scope ${D}${sysconfdir}/ivx/vehicle/
    fi
    # The stand-ins' files of Theia's tree. Their memory: about four times what they used. A group's name is no child's name, or Theia
    # refuses the file; a group gives up alone.
    install -d ${D}${nonarch_libdir}/theia/tree.d
    install -m 0644 ${UNPACKDIR}/tree.d/*.json ${D}${nonarch_libdir}/theia/tree.d/
    install -D -m 0644 ${UNPACKDIR}/ivx-dials-standin.service ${D}${systemd_system_unitdir}/ivx-dials-standin.service
    install -D -m 0644 ${UNPACKDIR}/70-ivx-fingers.rules ${D}${nonarch_libdir}/udev/rules.d/70-ivx-fingers.rules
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
    sed -i '/^ExecStart=/i Environment="IVX_DIALS_STANDIN_SCREEN=${IVX_DISPLAY_MODE}" "IVX_DIALS_STANDIN_SLICE=${IVX_DISPLAY_SLICE}"' ${D}${systemd_system_unitdir}/ivx-dials-standin.service
    grep -q 'IVX_DIALS_STANDIN_SLICE=' ${D}${systemd_system_unitdir}/ivx-dials-standin.service || bbfatal "the dials' stand-in is not told of the screen"
}
