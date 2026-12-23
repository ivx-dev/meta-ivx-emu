# The emulator image: QtGrpc for the Qt viewer of Nina's panel (panel.v1),
# USB tools to see the emulated dials, and the WebP image plugin for her scenes.
# The PipeWire tools (pw-dump, pw-cli; AGL builds PipeWire without pw-cat and so
# without pw-record and pw-play) to see and measure the
# audio graph AUD drives; the emulator's HDA card is the sink (vm.py audio).
IMAGE_INSTALL:append = " qtgrpc qtgrpc-qmlplugins usbutils qtimageformats-plugins ivx-emu-guest ivx-flexgw-sim \
    pipewire-tools"

# Nina's core with her rules. She has no key and no view of hers yet: without a key she runs and
# does not talk.
IMAGE_INSTALL:append = " nina-car-core"
