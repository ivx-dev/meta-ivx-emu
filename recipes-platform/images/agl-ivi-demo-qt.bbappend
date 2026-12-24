# The emulator image: QtGrpc for the Qt viewer of Nina's panel (panel.v1),
# USB tools to see the emulated dials, and the WebP image plugin for her scenes.
# The PipeWire tools (pw-dump, pw-cli; AGL builds PipeWire without pw-cat and so
# without pw-record and pw-play) to see and measure the
# audio graph AUD drives; the emulator's HDA card is the sink (vm.py audio).
IMAGE_INSTALL:append = " qtgrpc qtgrpc-qmlplugins usbutils qtimageformats-plugins ivx-emu-guest ivx-flexgw-sim \
    pipewire-tools"

# Nina: her core with her rules, her view in the System UI, and a question typed on a shell. She
# has no key: until one is put in she runs and does not talk.
IMAGE_INSTALL:append = " nina-car-core nina-car nina-car-try"

# The web engine for the plugins whose view is a page (Qt's published build: recipes-qt).
IMAGE_INSTALL:append = " qtwebengine-prebuilt"
