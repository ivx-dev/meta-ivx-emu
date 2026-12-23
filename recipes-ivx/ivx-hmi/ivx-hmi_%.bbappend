# The emulator has no vehicle, and asks no weather service: two stand-ins answer in their place
# (ivx-hmi vehicle/README.md, plugins/weather/README.md) and say that they are stand-ins.
# In this layer only, so that no car's image has them.
EXTRA_OECMAKE += "-DIVX_VEHICLE_STANDIN=ON -DIVX_WEATHER_STANDIN=ON"
PACKAGES =+ "ivx-vehicle-standin ivx-weather-standin"
SUMMARY:ivx-vehicle-standin = "The Vehicle Observer's stand-in, for the emulator"
FILES:ivx-vehicle-standin = "${libexecdir}/ivx/vehicle-standin"
SUMMARY:ivx-weather-standin = "The weather service's stand-in, for the emulator"
FILES:ivx-weather-standin = "${libexecdir}/ivx/weather-standin"
