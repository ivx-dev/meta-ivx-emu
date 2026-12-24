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

# For a test account, on the machine that builds: IVX_NINA_PROVISION is a folder like a person's ~/.config, set in the
# build's local configuration alone. These names are taken from it and no other is looked at. No package, so that
# neither a feed nor the shared state has a copy. Such an image is for this machine: whoever has it has the account.
IVX_NINA_PROVISION ??= ""
IVX_NINA_FILES = "fsttm/gemini.key nina/google-token.json nina/google-token-services.json nina/youtube.key"
ROOTFS_POSTPROCESS_COMMAND:append = "${@' ivx_nina_provision;' if d.getVar('IVX_NINA_PROVISION') else ''}"
do_rootfs[file-checksums] += "${@' '.join(d.getVar('IVX_NINA_PROVISION') + '/' + f + ':True' for f in d.getVar('IVX_NINA_FILES').split()) if d.getVar('IVX_NINA_PROVISION') else ''}"
ivx_nina_provision() {
    home=${IMAGE_ROOTFS}${localstatedir}/lib/nina
    ids=$(awk -F: '$1 == "nina" {print $3 ":" $4}' ${IMAGE_ROOTFS}${sysconfdir}/passwd)
    [ -n "$ids" ] || bbfatal "no user nina in the image"
    install -d -m 0700 $home $home/.config
    for f in ${IVX_NINA_FILES}; do
        if [ -f ${IVX_NINA_PROVISION}/$f ]; then
            install -d -m 0700 $home/.config/$(dirname $f)
            install -m 0600 ${IVX_NINA_PROVISION}/$f $home/.config/$f
            bbnote "provisioned: $f"
        else
            bbwarn "not there, left out: $f"
        fi
    done
    chown -R $ids $home
}
