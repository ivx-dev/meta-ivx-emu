SUMMARY = "The car's data partition: five folders of /var/lib lie on /data"
DESCRIPTION = "Bind mounts from the data partition, and for each service that needs one of the folders the word that it does not start without. \
Mender's client, SSH, the security zone, Tailscale and Theia need none of them: with a broken data partition the car can still be reached."
PR = "r1"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
SRC_URI = "file://ivx.mount file://nina.mount file://ivx-plugin-state.mount file://etcd.mount file://dials.mount"
S = "${UNPACKDIR}"
inherit allarch
do_configure[noexec] = "1"
do_compile[noexec] = "1"

# SERVICE:FOLDERS that it needs, with a comma between. ivx-bundle-resume and ivx-unit say it themselves.
IVX_DATA_NEEDS = "etcd:etcd nina-car-core:nina,ivx ivx-google:nina,ivx ivx-target:ivx ivx-system-ui:ivx,ivx-plugin-state \
    ivx-update-ask:ivx ivx-update-first:ivx ivx-plugind@:ivx ivx-plugind-look@:ivx"

do_install() {
    units=${D}${systemd_system_unitdir}
    install -d $units/local-fs.target.wants
    for f in ivx nina ivx-plugin-state etcd dials; do
        n="var-lib-$(echo $f | sed 's/-/\\x2d/g').mount"
        install -m 0644 ${S}/$f.mount "$units/$n"
        ln -s "../$n" "$units/local-fs.target.wants/$n"
    done
    for one in ${IVX_DATA_NEEDS}; do
        install -d $units/${one%%:*}.service.d
        echo "[Unit]" > $units/${one%%:*}.service.d/50-ivx-data.conf
        for f in $(echo ${one#*:} | tr , ' '); do echo "RequiresMountsFor=/var/lib/$f" >> $units/${one%%:*}.service.d/50-ivx-data.conf; done
    done
}
FILES:${PN} = "${systemd_system_unitdir}"
