# The emulator image: QtGrpc for the Qt viewer of Nina's panel (panel.v1),
# USB tools to see the emulated dials, and the WebP image plugin for her scenes.
# The PipeWire tools (pw-dump, pw-cat, pw-record, pw-cli) to see and measure the
# audio graph AUD drives; the emulator's HDA card is the sink (vm.py audio).
IMAGE_INSTALL:append = " qtgrpc qtgrpc-qmlplugins usbutils qtimageformats-plugins ivx-emu-guest ivx-flexgw-sim \
    pipewire-tools"
