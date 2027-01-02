SUMMARY = "The Theia base of an IVX head unit: supervisor unit, master manifest, OTA modules"
DESCRIPTION = "What colony's provision and orchestrate plays lay on a rig, \
done at image build time for a single head unit (role master, IVX-PLT-003 base): \
the supervisor's systemd unit and launcher, the master executor tree and per-FC \
config, the releases/<ver> and current links, TIPC at boot, a local etcd, and \
the Mender update modules that install Theia releases and software packages. \
The device's identity is not in the image: its key is made in the security zone \
(ivx-zone), a station lays its certificate there, and com's entry in the executor tree \
points com at them (com-zone-env.py)."
LICENSE = "Apache-2.0"
PR = "r8"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

THEIA_DIST ??= "${TOPDIR}/../theia-dist"
THEIA_RELEASE ??= "runtime-0.3.11"

SRC_URI = "file://theia-supervisor.service \
           file://tipc.conf \
           file://ivx-log.conf \
           file://audiod-log.conf \
           file://google-log-kept.conf \
           file://own-log-kept.conf \
           file://var-volatile-log-private.mount \
           file://${THEIA_DIST}/ota;subdir=dist \
           file://${THEIA_DIST}/manifest;subdir=dist"
S = "${UNPACKDIR}"

# The users that a file of the supervisor's tree may name for its child: IVX's services that are somebody of their own. Any
# other name is refused, and root always (Theia 0.3.7 and later).
IVX_CHILD_USERS ??= "nina"

# "1": Theia's services write their logs to /var/log/ivx/theia, kept over a restart. IVX_LOG_LIMIT: how big a file may grow and how many old ones
# are kept, as Theia 0.3.10 reads it behind the path: ";max=1M;keep=4". Without it a file grows without end.
IVX_LOG_FILES ??= ""
IVX_LOG_LIMIT ??= ""

inherit allarch systemd ivx-notices
require recipes-theia/theia-user.inc

SYSTEMD_SERVICE:${PN} = "theia-supervisor.service"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

DEPENDS = "theia-runtime"

# an absolute file:// keeps its whole path under subdir=
DIST = "${UNPACKDIR}/dist${THEIA_DIST}"

# A tool of the build, in no package: it stands with the layer's scripts.
CHILD_USERS := "${@os.path.normpath(d.getVar('THISDIR') + '/../../scripts/child-users.py')}"
COM_ZONE_ENV := "${@os.path.normpath(d.getVar('THISDIR') + '/../../scripts/com-zone-env.py')}"
LOG_FILES := "${@os.path.normpath(d.getVar('THISDIR') + '/../../scripts/log-files.py')}"
UCM_IMAGE_DIR := "${@os.path.normpath(d.getVar('THISDIR') + '/../../scripts/ucm-image-dir.py')}"
WITHOUT_SERVICE := "${@os.path.normpath(d.getVar('THISDIR') + '/../../scripts/without-service.py')}"
do_install[file-checksums] += "${WITHOUT_SERVICE}:True ${COM_ZONE_ENV}:True ${CHILD_USERS}:True ${UCM_IMAGE_DIR}:True ${LOG_FILES}:True"

do_install() {
    t=${D}/opt/theia
    install -d $t/bin $t/config $t/releases $t/dbbackup
    install -m 0755 ${DIST}/ota/theia-run.sh $t/bin/theia-run
    install -m 0644 ${DIST}/manifest/master/config/*.json $t/config/
    # com's TLS from the security zone: its key's URI form, the station's certificate, the fleet's CA, OpenSSL with
    # pkcs11-provider for com alone. The supervisor's env for com stands above theia-run's exports.
    python3 ${COM_ZONE_ENV} $t/config/executor.json
    python3 ${WITHOUT_SERVICE} $t/config/executor.json rds
    python3 ${CHILD_USERS} $t/config/executor.json ${IVX_CHILD_USERS}
    # Where UCM asks for the update that a person starts (ivx-update-modules).
    python3 ${UCM_IMAGE_DIR} $t/config/ucm.json
    if [ "${IVX_LOG_FILES}" = 1 ]; then
        python3 ${LOG_FILES} $t/config/executor.json /var/log/ivx/theia "${IVX_LOG_LIMIT}"
        install -D -m 0644 ${S}/ivx-log.conf ${D}${nonarch_libdir}/tmpfiles.d/ivx-log.conf
        # ivx-audiod is systemd's, not the supervisor's: its log's place is said beside its unit.
        install -D -m 0644 ${S}/audiod-log.conf ${D}${systemd_system_unitdir}/ivx-audiod.service.d/audiod-log.conf
        sed -i 's/@LIMIT@/${IVX_LOG_LIMIT}/' ${D}${systemd_system_unitdir}/ivx-audiod.service.d/audiod-log.conf
        # So are these three. Their packages say a folder in /var/log, which is memory: here it is on the data partition.
        for one in ivx-phone ivx-android-auto; do
            install -D -m 0644 ${S}/own-log-kept.conf ${D}${systemd_system_unitdir}/$one.service.d/log-kept.conf
            sed -i -e "s/@NAME@/$one/g" -e 's/@LIMIT@/${IVX_LOG_LIMIT}/' ${D}${systemd_system_unitdir}/$one.service.d/log-kept.conf
        done
        install -D -m 0644 ${S}/google-log-kept.conf ${D}${systemd_system_unitdir}/ivx-google.service.d/log-kept.conf
        install -m 0644 ${S}/var-volatile-log-private.mount ${D}${systemd_system_unitdir}/
    fi
    # What Theia's supervisor starts of IVX is a file for each group beside Theia's tree, which an update of Theia leaves
    # alone (Theia 0.3.3 or later). Every package brings its own: a plugin (ivx-hmi 3e45ff3 or later, plugins/tree.cmake), a stand-in.
    install -d ${D}/usr/lib/theia/tree.d
    # The same for what is installed on the car, a plugin from the marketplace: root's alone. The tree is read by whoever starts it.
    install -d ${D}${localstatedir}/lib/theia/tree.d
    install -m 0644 ${DIST}/manifest/machines.json $t/config/machines.json
    # The installed tree is the first release (colony's stage-release).
    ln -s /opt/theia $t/releases/${THEIA_RELEASE}
    ln -s releases/${THEIA_RELEASE} $t/current
    chown -R theia:theia $t

    install -D -m 0644 ${S}/theia-supervisor.service ${D}${systemd_system_unitdir}/theia-supervisor.service
    install -D -m 0644 ${S}/tipc.conf ${D}${sysconfdir}/modules-load.d/tipc.conf

    install -d ${D}${datadir}/mender/modules/v3
    # Not theia-app: it runs python3 (IVX image composition §1). Apps come as theia-swp.
    for m in theia-release theia-swp; do
        install -m 0755 ${DIST}/ota/modules/$m ${D}${datadir}/mender/modules/v3/$m
    done
}

FILES:${PN} = "/opt/theia /usr/lib/theia/tree.d ${localstatedir}/lib/theia ${sysconfdir} ${systemd_system_unitdir} ${nonarch_libdir}/tmpfiles.d ${datadir}/mender/modules"

# The climate's package (ivx-hvac-plugin's; ivx-hmi's simple one is removed). Set in the build's local configuration.
IVX_CLIMATE_PLUGIN ??= "ivx-plugin-hvac"
# The car's two dials: six keys in their place, or the real ones where the board has them (ivx-hmi's PACKAGECONFIG dials).
IVX_DIALS ??= "ivx-dials-standin"
RDEPENDS:${PN} = "bash theia-runtime theia-services ivx-etcd etcd-cpp-apiv3 \
    kernel-module-tipc openssl-bin tar zstd"
# In every image, and yet a bare one (IVX_BARE) can be without them.
RRECOMMENDS:${PN} = "${IVX_DIALS} ivx-vehicle-standin ivx-weather-standin ivx-plugin-web-radio ivx-plugin-weather ivx-plugin-feeds ${IVX_CLIMATE_PLUGIN} ivx-plugin-narration \
    ivx-plugin-timers ivx-plugin-routines ivx-plugin-settings ivx-plugin-videos ivx-plugin-agenda ivx-plugin-screen"
