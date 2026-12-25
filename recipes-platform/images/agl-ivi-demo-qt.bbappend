# The emulator image: QtGrpc for the Qt viewer of Nina's panel (panel.v1),
# USB tools to see the emulated dials, and the WebP image plugin for her scenes.
# The PipeWire tools (pw-dump, pw-cli; AGL builds PipeWire without pw-cat and so
# without pw-record and pw-play) to see and measure the
# audio graph AUD drives; the emulator's HDA card is the sink (vm.py audio).
IMAGE_INSTALL:append = " qtgrpc qtgrpc-qmlplugins usbutils qtimageformats-plugins ivx-emu-guest ivx-flexgw-sim \
    pipewire-tools"

# Nina: her core with her rules, her view in the System UI, and a question typed on a shell. She
# has no key: until one is put in she runs and does not talk.
IMAGE_INSTALL:append = " nina-car-core ivx-nina-view nina-car-try"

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

# Theia's own judgement of our plugins' files, with the image's own loader: a file it would refuse in the car, or a program
# that is not in the image, ends the build here.
ROOTFS_POSTPROCESS_COMMAND:append = " ivx_theia_tree_check;"
ivx_theia_tree_check() {
    # The folder as the car has it; the checker puts the root before it. One that is not there is "good" to it: so count.
    files=$(ls ${IMAGE_ROOTFS}/usr/lib/theia/tree.d | grep -c '^ivx-.*[.]json$' || true)
    out=$(PSEUDO_UNLOAD=1 ${IMAGE_ROOTFS}/usr/lib/ld-linux-x86-64.so.2 --library-path ${IMAGE_ROOTFS}/usr/lib \
        ${IMAGE_ROOTFS}/opt/theia/bin/theia-tree check ${IMAGE_ROOTFS}/opt/theia/config/executor.json \
        /usr/lib/theia/tree.d ${IMAGE_ROOTFS} 2>&1) || bbfatal "Theia refuses a file of its tree: $out"
    taken=$(echo "$out" | grep -c '^taken *ivx-' || true)
    [ "$files" -gt 0 ] && [ "$files" = "$taken" ] || bbfatal "$files plugins' files, $taken taken: $out"
    # A plugin with a process and no file would be in the car and never start.
    for d in ${IMAGE_ROOTFS}${libexecdir}/ivx/*/; do
        [ -f ${IMAGE_ROOTFS}/usr/lib/theia/tree.d/ivx-$(basename $d).json ] || bbfatal "nothing starts the plugin in $d"
    done
    bbnote "$out"
}
