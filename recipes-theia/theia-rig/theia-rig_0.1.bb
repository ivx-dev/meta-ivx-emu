SUMMARY = "The Theia base of an IVX head unit: supervisor unit, master manifest, OTA modules"
DESCRIPTION = "What colony's provision and orchestrate plays lay on a rig, \
done at image build time for a single head unit (role master, IVX-PLT-003 base): \
the supervisor's systemd unit and launcher, the master executor tree and per-FC \
config, the releases/<ver> and current links, TIPC at boot, a local etcd, and \
the Mender update modules that install Theia releases and software packages. \
The device's identity (/etc/theia/pki) is not in the image: provisioning adds it."
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

THEIA_DIST ??= "${TOPDIR}/../theia-dist"
THEIA_RELEASE ??= "runtime-0.3.2"

SRC_URI = "file://theia-supervisor.service \
           file://plugins.json \
           file://tipc.conf \
           file://${THEIA_DIST}/ota;subdir=dist \
           file://${THEIA_DIST}/manifest;subdir=dist"
S = "${UNPACKDIR}"

inherit allarch systemd
require recipes-theia/theia-user.inc

SYSTEMD_SERVICE:${PN} = "theia-supervisor.service"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

DEPENDS = "theia-runtime"

# an absolute file:// keeps its whole path under subdir=
DIST = "${UNPACKDIR}/dist${THEIA_DIST}"

do_install() {
    t=${D}/opt/theia
    install -d $t/bin $t/config $t/releases $t/dbbackup
    install -m 0755 ${DIST}/ota/theia-run.sh $t/bin/theia-run
    install -m 0644 ${DIST}/manifest/master/config/*.json $t/config/
    # IVX's plugins are children of the same supervisor, each in a group of its own that gives
    # up alone (on_limit, Theia 520ed977 or later: an older one ends as a whole).
    # memory_max_bytes, real memory (Theia 18eb9dde or later): 64 MiB for a plugin (ivx-controller, 24 December); after an
    # hour of radio and news none had used 16. Our stand-ins: about four times what they used.
    python3 - ${DIST}/manifest/master/config/executor.json ${S}/plugins.json $t/config/executor.json <<'EOF'
import json, sys
tree, plugins = (json.load(open(p)) for p in sys.argv[1:3])
tree["children"] += plugins
json.dump(tree, open(sys.argv[3], "w"), indent=2)
EOF
    install -m 0644 ${DIST}/manifest/machines.json $t/config/machines.json
    # The installed tree is the first release (colony's stage-release).
    ln -s /opt/theia $t/releases/${THEIA_RELEASE}
    ln -s releases/${THEIA_RELEASE} $t/current
    chown -R theia:theia $t

    install -d -m 0750 ${D}${sysconfdir}/theia/pki
    chgrp theia ${D}${sysconfdir}/theia/pki

    install -D -m 0644 ${S}/theia-supervisor.service ${D}${systemd_system_unitdir}/theia-supervisor.service
    install -D -m 0644 ${S}/tipc.conf ${D}${sysconfdir}/modules-load.d/tipc.conf

    install -d ${D}${datadir}/mender/modules/v3
    # Not theia-app: it runs python3 (IVX image composition §1). Apps come as theia-swp.
    for m in theia-release theia-swp; do
        install -m 0755 ${DIST}/ota/modules/$m ${D}${datadir}/mender/modules/v3/$m
    done
}

FILES:${PN} = "/opt/theia ${sysconfdir} ${systemd_system_unitdir} ${datadir}/mender/modules"

RDEPENDS:${PN} = "bash theia-runtime theia-services ivx-etcd etcd-cpp-apiv3 \
    kernel-module-tipc openssl-bin tar zstd ivx-plugin-web-radio \
    ivx-plugin-weather ivx-plugin-feeds ivx-plugin-hvac ivx-plugin-narration ivx-plugin-timers ivx-plugin-settings ivx-plugin-videos ivx-plugin-agenda ivx-plugin-screen openvirtualkeyboard ivx-dials-standin ivx-vehicle-standin ivx-weather-standin"
