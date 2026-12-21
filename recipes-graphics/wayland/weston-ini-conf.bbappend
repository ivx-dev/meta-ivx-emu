# The IVX display, defined in one place per board and kept under control.
#
# AGL's default for qemu (meta-agl-core: WESTON_DISPLAYS:append:qemuall = " virtual-90") is
# its portrait demo layout, Virtual-1 at 1920x1080 rotated 90 degrees. The compositor applied
# that after boot and the emulator lost the 1280x400 console mode. IVX's main display is the
# 7.9 in 1280x400 landscape panel; the emulator presents the same geometry.
#
#   IVX_DISPLAY_OUTPUT     the DRM connector: Virtual-1 here; on the car board the DSI
#                          connector (DSI-1), whose panel timing comes from the device-tree
#                          panel node (meta-ivx-bsp), so mode and DT must agree
#   IVX_DISPLAY_MODE       WxH@Hz; give the refresh: without it the compositor takes the
#                          highest one offered for that size (75 Hz under QEMU)
#   IVX_DISPLAY_TRANSFORM  normal | rotate-90 | rotate-180 | rotate-270 | flipped...
#   IVX_DISPLAY_ACTIVATION the area applications get, WxH+X,Y; empty = the whole display
#                          (agl-compositor refuses an area equal to the output: its check
#                          is a strict "<", so the whole display is given by leaving it out)
#
# The emulator's kernel mode (video=Virtual-1:1280x400@60) and its virtio-gpu size are set
# from the same numbers by the emulator control service (ivxemu.vm.VmConfig).
IVX_DISPLAY_OUTPUT ?= "Virtual-1"
IVX_DISPLAY_MODE ?= "1280x400@60"
IVX_DISPLAY_TRANSFORM ?= "normal"
IVX_DISPLAY_ACTIVATION ?= ""

WESTON_DISPLAYS:remove = "virtual-90 virtual-0 virtual-180 virtual-270 hdmi-a-1-90"
WESTON_DISPLAYS:append = " ivx-display"

do_compile:prepend() {
    cat > ${UNPACKDIR}/ivx-display.cfg <<EOC
[output]
name=${IVX_DISPLAY_OUTPUT}
mode=${IVX_DISPLAY_MODE}
transform=${IVX_DISPLAY_TRANSFORM}
EOC
    if [ -n "${IVX_DISPLAY_ACTIVATION}" ]; then
        echo "activation-area=${IVX_DISPLAY_ACTIVATION}" >> ${UNPACKDIR}/ivx-display.cfg
    fi
}
