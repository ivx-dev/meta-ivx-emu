# The maps' disk is there before the plugin when the application comes as a bundle: its rule for udev is new then and the disk was
# seen long ago. So the disk is looked at again and mounted before the plugin starts, which looks for its maps only once. It is the
# system part's, as the rule and the mount are: a package of the marketplace has no script.
pkg_postinst:ivx-navigation-system() {
    if [ -z "$D" ] && [ -e /dev/disk/by-label/ivx-maps ]; then
        udevadm control --reload || true
        systemctl daemon-reload || true
        systemctl start data-maps.mount || true
    fi
}
