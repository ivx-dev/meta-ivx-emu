# The System UI itself comes from meta-ivx. The emulator's image also carries the FM
# fixture, so that a feature can be opened from the launcher.
RDEPENDS:${PN}:append = " ivx-feature-radio"
