SUMMARY = "Theia runtime: the supervisor (execution management), theia-tree, theia-update and theia-migrate"
DESCRIPTION = "The supervisor starts and keeps every Theia function cluster \
(IVX-PLT-003: base owns activation); theia-tree lists and reloads its tree's files; \
theia-update does what a Mender update does on the board (theia-rig's two modules only \
call it), and theia-migrate the migration of the settings it may bring."

THEIA_PROGRAMS = "supervisor theia-tree theia-update theia-migrate"

require recipes-theia/theia-dist.inc

require recipes-theia/theia-user.inc

do_install() {
    install -d ${D}/opt/theia/bin
    for p in ${THEIA_PROGRAMS}; do
        install -m 0755 ${S}/opt/theia/bin/$p ${D}/opt/theia/bin/
    done
    chown -R theia:theia ${D}/opt/theia
}

FILES:${PN} = "${@' '.join('/opt/theia/bin/' + p for p in d.getVar('THEIA_PROGRAMS').split())}"
DIRFILES = "1"

# The supervisor's capabilities are file capabilities (it runs as theia): cap_sys_nice for RT priorities, cap_net_admin
# for TIPC, cap_setuid and cap_setgid to start a child as the user that the tree names (ivx-docs, IVX-PLT-SUP), and cap_kill to stop
# it again: without it the first base with such children hung at its first bundle (28 December 2026). A child
# with a user of its own keeps none of them. setcap here, at rootfs time; theia's own postinst does it again on an OTA
# update (so libcap-bin).
PACKAGE_WRITE_DEPS += "libcap-native"
# coreutils: theia-update copies a release with cp -a, which must keep the capabilities (busybox does not).
RDEPENDS:${PN} += "libcap-bin shadow coreutils"
pkg_postinst:${PN}() {
    setcap cap_sys_nice,cap_net_admin,cap_setuid,cap_setgid,cap_kill+eip $D/opt/theia/bin/supervisor
}
