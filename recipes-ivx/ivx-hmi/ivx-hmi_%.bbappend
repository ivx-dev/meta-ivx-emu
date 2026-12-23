# The emulator has no vehicle: a stand-in answers at the Vehicle Observer's address, with a
# fixed place (ivx-hmi vehicle/README.md). In this layer only, so that no car's image has it.
EXTRA_OECMAKE += "-DIVX_VEHICLE_STANDIN=ON"
PACKAGES =+ "ivx-vehicle-standin"
SUMMARY:ivx-vehicle-standin = "The Vehicle Observer's stand-in, for the emulator"
FILES:ivx-vehicle-standin = "${libexecdir}/ivx/vehicle-standin"
