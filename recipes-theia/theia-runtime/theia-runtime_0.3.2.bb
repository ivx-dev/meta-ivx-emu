SUMMARY = "Theia runtime: the supervisor (execution management) and theia-migrate"
DESCRIPTION = "The supervisor starts and keeps every Theia function cluster \
(IVX-PLT-003: base owns activation); theia-migrate is the on-device config \
migration and UCM adoption tool the OTA modules call."

require recipes-theia/theia-dist.inc

require recipes-theia/theia-user.inc

do_install() {
    install -d ${D}/opt/theia/bin
    install -m 0755 ${S}/opt/theia/bin/supervisor ${S}/opt/theia/bin/theia-migrate ${D}/opt/theia/bin/
    chown -R theia:theia ${D}/opt/theia
}

FILES:${PN} = "/opt/theia/bin/supervisor /opt/theia/bin/theia-migrate"
DIRFILES = "1"

# The supervisor's two capabilities are file capabilities (it runs as theia):
# cap_sys_nice for RT priorities, cap_net_admin for TIPC. setcap here, at rootfs
# time; theia's own postinst does it again on an OTA update (so libcap-bin).
PACKAGE_WRITE_DEPS += "libcap-native"
RDEPENDS:${PN} += "libcap-bin shadow"
pkg_postinst:${PN}() {
    setcap cap_sys_nice,cap_net_admin+eip $D/opt/theia/bin/supervisor
}
