SUMMARY = "Mender's update module for IVX: a bundle of the application with its plugins"
# r6: a group of Theia's whose environment files changed is started anew.
PR = "r6"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
SRC_URI = "file://ivx-bundle file://ivx-bundle-resume.service file://Sync_Enter_10_parked file://mender-inventory-ivx file://vehicle-domains \
           file://ivx-update-ask file://ivx-update-station file://ivx-update-step file://ivx-update.conf file://ivx-update-ask.path file://ivx-update-ask.service \
           file://ivx-update-inventory.service file://ivx-update-inventory.timer file://ivx-update-first.service file://ivx-update-first.timer \
           file://Sync_Enter_05_ivx_consent file://Download_Leave_50_ivx_same file://Download_Error_50_ivx_failed file://Idle_Enter_50_ivx_over"
S = "${UNPACKDIR}"
inherit allarch systemd ivx-notices
SYSTEMD_SERVICE:${PN} = "ivx-bundle-resume.service ivx-update-ask.path ivx-update-inventory.timer ivx-update-first.timer"
# "1": a file for each program's log (theia-rig), and so for a plugin of the marketplace too, which names none itself (ivx-bundle's `logged`).
IVX_LOG_FILES ??= ""
IVX_LOG_LIMIT ??= ""
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${datadir}/mender/modules/v3 ${D}${sysconfdir}/mender/scripts
    install -m 0755 ${S}/ivx-bundle ${D}${datadir}/mender/modules/v3/
    install -D -m 0644 ${S}/ivx-bundle-resume.service ${D}${systemd_system_unitdir}/ivx-bundle-resume.service
    for one in Sync_Enter_05_ivx_consent Sync_Enter_10_parked Download_Leave_50_ivx_same Download_Error_50_ivx_failed Idle_Enter_50_ivx_over; do
        install -m 0755 ${S}/$one ${D}${sysconfdir}/mender/scripts/
    done
    # The update that a person starts (ivx-docs, IVX-PLT-UPD): UCM asks, this answers.
    install -D -m 0755 ${S}/ivx-update-ask ${D}${libexecdir}/ivx-update/ask
    install -m 0755 ${S}/ivx-update-step ${D}${libexecdir}/ivx-update/step
    install -m 0755 ${S}/ivx-update-station ${D}${libexecdir}/ivx-update/station
    install -D -m 0644 ${S}/ivx-update.conf ${D}${nonarch_libdir}/tmpfiles.d/ivx-update.conf
    for one in ivx-update-ask.path ivx-update-ask.service ivx-update-inventory.service ivx-update-inventory.timer ivx-update-first.service ivx-update-first.timer; do
        install -m 0644 ${S}/$one ${D}${systemd_system_unitdir}/
    done
    install -D -m 0755 ${S}/mender-inventory-ivx ${D}${datadir}/mender/inventory/mender-inventory-ivx
    install -D -m 0644 ${S}/vehicle-domains ${D}${datadir}/ivx/vehicle-domains
    if [ "${IVX_LOG_FILES}" = 1 ]; then
        [ -n "${IVX_LOG_LIMIT}" ] || bbfatal "IVX_LOG_FILES without IVX_LOG_LIMIT: a plugin's log would grow without end"
        install -d ${D}${sysconfdir}/ivx
        echo "${IVX_LOG_LIMIT}" > ${D}${sysconfdir}/ivx/plugin-logs
    fi
    echo 3 > ${D}${sysconfdir}/mender/scripts/version       # the scripts' format, which Mender asks for
}
# Whose each domain of the vehicle is: of the bundle, so that a new plugin can bring a new one.
PACKAGES =+ "ivx-vehicle-domains"
SUMMARY:ivx-vehicle-domains = "Whose each domain of the vehicle's signals is"
FILES:ivx-vehicle-domains = "${datadir}/ivx/vehicle-domains"
FILES:${PN} = "${sysconfdir}/ivx/plugin-logs ${datadir}/mender/modules/v3 ${datadir}/mender/inventory ${sysconfdir}/mender/scripts ${systemd_system_unitdir} ${libexecdir}/ivx-update ${nonarch_libdir}/tmpfiles.d"
# rpm2cpio | cpio reads a package's scope file, openssl signs its token; theia-state says whether the car is parked
# mender-artifact checks and opens one plugin's artifact; flock: one change at a time
RDEPENDS:${PN} = "rpm mender-update mender-artifact util-linux-flock findutils cpio openssl-bin theia-services"
# ivx-update/station: the server by curl, its answers by jq, the token by busctl (systemd). ivx-update/ask: the group of who may ask. ivx-bundle: oFono's
# calls by busctl and jq, each question within coreutils' timeout
RDEPENDS:${PN} += "curl jq mender-auth coreutils ivx-service-users"
# an image with nothing of the application gets it with its first bundle
RRECOMMENDS:${PN} = "ivx-vehicle-domains"
