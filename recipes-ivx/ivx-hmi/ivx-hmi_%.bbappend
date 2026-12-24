# The emulator has no vehicle, and asks no weather service: two stand-ins answer in their place
# (ivx-hmi vehicle/README.md, plugins/weather/README.md) and say that they are stand-ins.
# In this layer only, so that no car's image has them.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
# The cabin's air is the emulator's Databroker's (ivx-flexgw-sim publishes it); its token is made with the image.
SRC_URI += "file://vehicle-standin file://ivx-vehicle-standin.scope file://ivx-dials-standin.service"
DEPENDS += "grpc grpc-native protobuf protobuf-native"
EXTRA_OECMAKE += "-DIVX_VEHICLE_STANDIN=ON -DIVX_VEHICLE_BROKER=ON -DIVX_WEATHER_STANDIN=ON -DIVX_DIALS_STANDIN=ON"
PACKAGES =+ "ivx-vehicle-standin ivx-weather-standin ivx-dials-standin"
SYSTEMD_PACKAGES += "ivx-dials-standin"
SUMMARY:ivx-vehicle-standin = "The Vehicle Observer's stand-in, for the emulator"
FILES:ivx-vehicle-standin = "${libexecdir}/ivx/vehicle-standin ${sysconfdir}/ivx/vehicle-standin ${sysconfdir}/ivx/vehicle"
CONFFILES:ivx-vehicle-standin = "${sysconfdir}/ivx/vehicle-standin"
SUMMARY:ivx-weather-standin = "The weather service's stand-in, for the emulator"
FILES:ivx-weather-standin = "${libexecdir}/ivx/weather-standin"
SUMMARY:ivx-dials-standin = "Six keys in place of the car's two dials, for the emulator"
FILES:ivx-dials-standin = "${libexecdir}/ivx/dials-standin ${systemd_system_unitdir}/ivx-dials-standin.service"
SYSTEMD_SERVICE:ivx-dials-standin = "ivx-dials-standin.service"

do_install:append() {
    install -D -m 0644 ${UNPACKDIR}/vehicle-standin ${D}${sysconfdir}/ivx/vehicle-standin
    install -D -m 0644 ${UNPACKDIR}/ivx-vehicle-standin.scope ${D}${sysconfdir}/ivx/vehicle/ivx-vehicle-standin.scope
    install -D -m 0644 ${UNPACKDIR}/ivx-dials-standin.service ${D}${systemd_system_unitdir}/ivx-dials-standin.service
}
