SUMMARY = "The security zone of a unit, emulated in a folder: its layout, its identity, and root's programs' keys made in it"
DESCRIPTION = "At every start, before the update client and the shell server: /security-zone with its modes, the unit id, \
the lifecycle, the fleet's public files from the image, the update client's key made in its own SoftHSM2 store (through \
pkcs11-provider) and the shell server's host key. A key is made once on the unit and never a second time without a new \
enrolment. The zone is emulated: root on the unit can use its keys, and it says so. Its second unit makes Theia's \
identity key (com's TLS key) in a token of its own, owned by the zone's user, with its certificate request."
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
SRC_URI = "file://ivx-zone file://ivx-zone-token.c file://ivx-zone.service file://openssl-mender-auth.cnf \
           file://mender-authd.conf file://sshd-zone.conf file://sshdgenkeys.conf file://05-ivx-zone.conf \
           file://ivx-zone-theia.service file://openssl-theia.cnf file://theia-supervisor-zone.conf \
           file://p11-kit-theia.socket file://p11-kit-theia.service file://openssl-com.cnf \
           file://ivx-zone-theia-cert.path file://ivx-zone-theia-cert.service"
S = "${UNPACKDIR}"
inherit systemd useradd
SYSTEMD_SERVICE:${PN} = "ivx-zone.service ivx-zone-theia.service p11-kit-theia.socket ivx-zone-theia-cert.path"
# The zone's own user owns Theia's token (p11-kit server serves it as this user); theia owns com's PIN file. Static ids
# in files/ivx-passwd and files/ivx-group.
USERADD_PACKAGES = "${PN}"
GROUPADD_PARAM:${PN} = "--system ivx-zone; --system theia"
USERADD_PARAM:${PN} = "--system --gid ivx-zone --no-create-home --home-dir /security-zone --shell /sbin/nologin ivx-zone; \
                       --system --gid theia --no-create-home --home-dir /opt/theia --shell /sbin/nologin theia"
DEPENDS = "p11-kit openssl"
do_configure[noexec] = "1"
# The store's first initialisation, and a far pack's key put into Theia's token, by PKCS#11 itself (no PIN on a command
# line; the key read by libcrypto; nothing of IVX on a unit is Python).
do_compile() {
    ${CC} ${CFLAGS} ${LDFLAGS} -I${STAGING_INCDIR}/p11-kit-1 -o ${B}/ivx-zone-token ${S}/ivx-zone-token.c -lcrypto -ldl
}
do_install() {
    install -D -m 0755 ${S}/ivx-zone ${D}${libexecdir}/ivx/ivx-zone
    install -D -m 0755 ${B}/ivx-zone-token ${D}${libexecdir}/ivx/ivx-zone-token
    install -D -m 0644 ${S}/ivx-zone.service ${D}${systemd_system_unitdir}/ivx-zone.service
    install -D -m 0644 ${S}/ivx-zone-theia.service ${D}${systemd_system_unitdir}/ivx-zone-theia.service
    install -D -m 0644 ${S}/ivx-zone-theia-cert.path ${D}${systemd_system_unitdir}/ivx-zone-theia-cert.path
    install -D -m 0644 ${S}/ivx-zone-theia-cert.service ${D}${systemd_system_unitdir}/ivx-zone-theia-cert.service
    install -D -m 0644 ${S}/theia-supervisor-zone.conf ${D}${systemd_system_unitdir}/theia-supervisor.service.d/ivx-zone.conf
    install -D -m 0644 ${S}/p11-kit-theia.socket ${D}${systemd_system_unitdir}/p11-kit-theia.socket
    install -D -m 0644 ${S}/p11-kit-theia.service ${D}${systemd_system_unitdir}/p11-kit-theia.service
    install -d ${D}${sysconfdir}/ivx/zone
    sed 's,@LIBDIR@,${libdir},g' ${S}/openssl-mender-auth.cnf > ${D}${sysconfdir}/ivx/zone/openssl-mender-auth.cnf
    chmod 0644 ${D}${sysconfdir}/ivx/zone/openssl-mender-auth.cnf
    sed 's,@LIBDIR@,${libdir},g' ${S}/openssl-theia.cnf > ${D}${sysconfdir}/ivx/zone/openssl-theia.cnf
    chmod 0644 ${D}${sysconfdir}/ivx/zone/openssl-theia.cnf
    sed 's,@LIBDIR@,${libdir},g' ${S}/openssl-com.cnf > ${D}${sysconfdir}/ivx/zone/openssl-com.cnf
    chmod 0644 ${D}${sysconfdir}/ivx/zone/openssl-com.cnf
    echo "The shell server's host key is made in the security zone (ivx-zone), never in /etc/ssh." \
        > ${D}${sysconfdir}/ivx/zone/ssh-host-key-in-zone
    install -D -m 0644 ${S}/mender-authd.conf ${D}${systemd_system_unitdir}/mender-authd.service.d/ivx-zone.conf
    install -D -m 0644 ${S}/sshd-zone.conf ${D}${systemd_system_unitdir}/sshd@.service.d/ivx-zone.conf
    install -D -m 0644 ${S}/sshdgenkeys.conf ${D}${systemd_system_unitdir}/sshdgenkeys.service.d/ivx-zone.conf
    install -D -m 0644 ${S}/05-ivx-zone.conf ${D}${sysconfdir}/ssh/sshd_config.d/05-ivx-zone.conf
}
FILES:${PN} = "${libexecdir}/ivx ${systemd_system_unitdir} ${sysconfdir}/ivx/zone ${sysconfdir}/ssh/sshd_config.d"
# The engine (SoftHSM2, pkcs11-provider with the curve by its name, p11-kit), the programs the script calls, and the
# fleet's public files that it lays into trust/.
RDEPENDS:${PN} = "softhsm pkcs11-provider p11-kit openssl-bin openssh-keygen ivx-fleet-trust coreutils"
