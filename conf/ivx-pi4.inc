# A Raspberry Pi 4 on the bench with the emulator's image: the same plugins and stand-ins, its own screen and its own name.
# A development board, never a car. ivx's scripts/build-image includes this file for it.
require conf/ivx-emu.inc

# The monitor's mode and the product's screen in it are the board's (meta-ivx-bsp, conf/layer.conf).

# A bundle is native code: one that is made for the emulator is offered to no board.
MENDER_DEVICE_TYPE = "ivx-pi4"
MENDER_DEVICE_TYPES_COMPATIBLE = "ivx-pi4"
