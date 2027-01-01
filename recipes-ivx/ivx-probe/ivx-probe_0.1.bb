SUMMARY = "For a TEST UNIT alone: a laptop leads the made-up car"
DESCRIPTION = "The vehicle's stand-in (ivx-flexgw-sim's program) as a child of Theia's supervisor, with a door for the demo's dashboard: over ssh, \
one laptop at a time sets a fixed list of signals within their ranges, reads them, asks for the planned route and says whether the made-up \
car is parked, ready or driving. All of it goes back by itself three seconds after the laptop is silent. \
In no image and in no bundle for a car that drives: it is the one writer of the vehicle's signals, in the vehicle's stead."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
# One source for both: the image's stand-in, and this with -DIVX_PROBE=ON.
FILESEXTRAPATHS:prepend := "${THISDIR}/../ivx-flexgw-sim/files:"
SRC_URI = "file://src file://flexgw-start.json file://ivx-probed.json file://ivx-probe.conf \
           file://40-ivx-probe.conf file://60-ivx-probe.rules"
S = "${UNPACKDIR}/src"
PR = "r1"
DEPENDS = "grpc grpc-native protobuf protobuf-native openssl jsoncpp kuksa-databroker"
inherit cmake pkgconfig useradd
EXTRA_OECMAKE = "-DKUKSA_PROTOS=${STAGING_INCDIR} -DIVX_PROBE=ON"

do_install:append() {
    # The key's only command and the login's shell: the program itself, which by this name joins its two ends to the door and looks at no word.
    ln -s ivx-probe ${D}${bindir}/ivx-probe-relay
    install -D -m 0644 ${UNPACKDIR}/ivx-probed.json ${D}${nonarch_libdir}/theia/tree.d/ivx-probed.json
    sed -i 's/@VERSION@/${PV}/' ${D}${nonarch_libdir}/theia/tree.d/ivx-probed.json
    install -D -m 0644 ${UNPACKDIR}/ivx-probe.conf ${D}${nonarch_libdir}/tmpfiles.d/ivx-probe.conf
    install -D -m 0644 ${UNPACKDIR}/40-ivx-probe.conf ${D}${sysconfdir}/ssh/sshd_config.d/40-ivx-probe.conf
    install -D -m 0644 ${UNPACKDIR}/60-ivx-probe.rules ${D}${nonarch_base_libdir}/udev/rules.d/60-ivx-probe.rules
    # The stand-in's start values, and a fix and a speed besides: what a moment or a drive changes must have a value to go back to.
    python3 - ${UNPACKDIR}/flexgw-start.json ${D}${datadir}/ivx/probe-start.json <<'P'
import json, os, sys
start = json.load(open(sys.argv[1]))
start |= {"Vehicle.Speed": 0, "Vehicle.CurrentLocation.GNSSReceiver.FixType": "TWO_D"}
os.makedirs(os.path.dirname(sys.argv[2]), exist_ok=True)
json.dump(start, open(sys.argv[2], "w"), indent=2)
P
    chmod 0644 ${D}${datadir}/ivx/probe-start.json
    # The image's own stand-in does not start beside it: an empty file masks a unit, as a link to /dev/null does.
    install -D -m 0644 /dev/null ${D}${sysconfdir}/systemd/system/ivx-flexgw-sim.service
}
FILES:${PN} += "${nonarch_libdir} ${nonarch_base_libdir}/udev ${datadir}/ivx ${sysconfdir}"

# Two users. ivx-probed writes the signals: the updater makes it, for the supervisor's group of that name. ivx-probe is who comes by ssh and has
# nothing but the door: made here, its number in files/ivx-passwd.
USERADD_PACKAGES = "${PN}"
USERADD_PARAM:${PN} = "--system --home-dir / --no-create-home --shell ${bindir}/ivx-probe-relay --user-group ivx-probe"
# WHY IT HAS NO SCOPE: this is for a lab unit alone, where it stands in the place of the image's stand-in and uses that one's token, so it brings
# no new right to any unit; where the image has no stand-in it can say nothing. The token is its group's while this is installed (tmpfiles),
# and root's alone again when it goes.
pkg_postrm:${PN}() {
    t=$D${sysconfdir}/ivx/vehicle/ivx-flexgw-sim.token
    [ ! -f $t ] || { chown root:root $t && chmod 0600 $t; }
    c=$D${sysconfdir}/ivx/vehicle-standin
    [ ! -f $c ] || { chown root:root $c && chmod 0644 $c; }
}
# The laptop's public key is no part of this: it is laid on the one unit, in /etc/ssh/ivx-probe.keys (root's, 0644).
RDEPENDS:${PN} = "kuksa-certificates-agl-ca openssh-sshd"
