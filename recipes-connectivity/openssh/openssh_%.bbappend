# The unit's host key is in the security zone (ivx-zone, sshd_config.d/05-ivx-zone.conf). A HostKey line in the main
# file would add a key of /etc/ssh beside it: they are taken out.
do_install:append() {
    sed -i '/^HostKey /d' ${D}${sysconfdir}/ssh/sshd_config
    [ ! -f ${D}${sysconfdir}/ssh/sshd_config_readonly ] || sed -i '/^HostKey /d' ${D}${sysconfdir}/ssh/sshd_config_readonly
}
