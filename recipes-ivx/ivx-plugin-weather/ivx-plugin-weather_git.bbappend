# The weather is MET Norway's, for the place in vehicle-standin. The service's own stand-in is there for a trial without it (the plugin's
# README.md: IVX_WEATHER_FROM in /usr/lib/theia/tree.d/ivx-weather.json). In this layer only, so that no car's image has it.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://ivx-weather-standin.json"
EXTRA_OECMAKE += "-DIVX_WEATHER_STANDIN=ON"
do_install:append() {
    install -D -m 0644 ${UNPACKDIR}/ivx-weather-standin.json ${D}${nonarch_libdir}/theia/tree.d/ivx-weather-standin.json
}
PACKAGES =+ "ivx-weather-standin"
SUMMARY:ivx-weather-standin = "The weather service's stand-in, for the emulator"
FILES:ivx-weather-standin = "${libexecdir}/ivx/weather-standin ${nonarch_libdir}/theia/tree.d/ivx-weather-standin.json"
