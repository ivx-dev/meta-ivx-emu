# The emulator image's build settings, on top of what aglsetup.sh generates.
# ivx's scripts/build-image includes this file: require conf/ivx-emu.inc
# Nothing else is written into local.conf by hand. THEIA_DIST is the build
# machine's and is set by the script.

# The panel's geometry (meta-ivx, weston-ini-conf). The kernel mode (video=Virtual-1:1280x400@60)
# and the virtio-gpu size are set from the same numbers by the emulator (ivxemu.vm.VmConfig).
# The slice stays empty: agl-compositor refuses an activation area equal to the output.
IVX_DISPLAY_OUTPUT = "Virtual-1"
IVX_DISPLAY_MODE = "1280x400@60"

# A development image: it carries the plugin installer and loads what that installed.
# The listing's commit comes here with the first one of ivx-dev/ivx-plugins.
IVX_PLUGIN_INSTALL = "1"

# The key of the vehicle's tokens stays in the image (root alone reads it), so that a bundle can bring a plugin with a new right
# on the vehicle (ivx-bundle). Without it such a plugin needs a new image.
IVX_VEHICLE_KEY_ON_UNIT = "1"

# Nothing is behind the machine's second serial port: a login there is started again for ever.
SERIAL_CONSOLES:qemux86-64 = "115200;ttyS0"

# Room for software packages installed after the factory image (KB).
IMAGE_ROOTFS_EXTRA_SPACE = "1048576"

# What grows in a car lies on a partition of its own, here as on a board (recipes-ivx/ivx-data, files/wic).
IVX_DATA_PARTITION = "1"
WKS_FILE:qemux86-64 = "ivx-emu.wks"

# Each program's log in a file of its own under /var/log/ivx, kept over a restart (theia-rig, nina-car-core). At 1 MB a new file begins, four
# old ones are kept: 5 MB for a program at most.
IVX_LOG_FILES = "1"
IVX_LOG_LIMIT = ";max=1M;keep=4"
# Nina's line for a tool's call says its values here, but places and secrets. Never a car's.
NINA_LOG_VALUES = "1"
# The maps, from the same server on the host as the marketplace of the test guests: 10.0.2.2 is the host as QEMU's guest sees it.
IVX_MAPS_SERVER = "http://10.0.2.2:8772"
# The emulator's Databroker, for day and night (nina-car-core). Its token is made with the image, or with the bundle.
IVX_VEHICLE_BROKER = "127.0.0.1:55555"
require conf/ivx-emu-mender.inc
