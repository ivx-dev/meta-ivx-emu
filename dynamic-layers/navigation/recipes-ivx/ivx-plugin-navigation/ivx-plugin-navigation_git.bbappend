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

# Which server this machine loads its maps from (the plugin's README.md, "Maps by region"). Said by the machine's configuration: without
# it there is no file, and the panel says that this car has no server for maps.
IVX_MAPS_SERVER ??= ""
do_install:append() {
    if [ -n "${IVX_MAPS_SERVER}" ]; then
        install -d ${D}${sysconfdir}/ivx
        printf '{"server": "%s"}\n' '${IVX_MAPS_SERVER}' > ${D}${sysconfdir}/ivx/maps.json
        chmod 0644 ${D}${sysconfdir}/ivx/maps.json
    fi
}
FILES:ivx-navigation-system += "${sysconfdir}/ivx/maps.json"
