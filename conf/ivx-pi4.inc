# A Raspberry Pi 4 on the bench with the emulator's image: the same plugins and stand-ins, its own screen and its own name.
# A development board, never a car. ivx's scripts/build-image includes this file for it.
require conf/ivx-emu.inc
# Not before the emulator has shown that the limit to a file's size holds: a card fills up.
IVX_LOG_FILES = ""
# What is said to Nina and what her tools are given stands in the log of the emulator alone (revisor, 28 December 2026).
NINA_LOG_VALUES = ""
# That server is on the emulator's host: a board does not reach it.
IVX_MAPS_SERVER = ""
# Nor day and night, until the emulator has shown it.
IVX_VEHICLE_BROKER = ""

# The monitor's mode and the product's screen in it are the board's (meta-ivx-bsp, conf/layer.conf).

# A bundle is native code: one that is made for the emulator is offered to no board.
MENDER_DEVICE_TYPE = "ivx-pi4"
MENDER_DEVICE_TYPES_COMPATIBLE = "ivx-pi4"

# The card: boot, system, and the rest for data (meta-ivx-bsp, wic/ivx-pi4.wks). What grows in a car lies on the third partition; the tool
# that writes the card widens it to the card's end, and the file system follows at the first start.
WKS_FILE:raspberrypi4-64 = "ivx-pi4.wks"
