SUMMARY = "The fleet's public files that a unit trusts: the fleet's CA, both release keys, the shell CA"
DESCRIPTION = "Taken at build time from IVX_FLEET_TRUST_DIR, a folder of public files that the build's own \
configuration names (never a layer): fleet-ca.crt, release/release.pem, release/spare.pem and, when the fleet has one, \
shell-ca.pub. ivx-zone lays them into the security zone's trust/ at the first start. An image is built for one fleet."
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
inherit allarch
IVX_FLEET_TRUST_DIR ??= ""
IVX_FLEET_TRUST_FILES = "fleet-ca.crt release/release.pem release/spare.pem"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install[vardeps] += "IVX_FLEET_TRUST_DIR"
do_install[file-checksums] += "${@' '.join('%s/%s:False' % (d.getVar('IVX_FLEET_TRUST_DIR'), f) for f in (d.getVar('IVX_FLEET_TRUST_FILES') + ' shell-ca.pub').split()) if d.getVar('IVX_FLEET_TRUST_DIR') else ''}"
python do_install() {
    import os
    src = d.getVar("IVX_FLEET_TRUST_DIR")
    if not src:
        bb.fatal("IVX_FLEET_TRUST_DIR is not set: an image is built for one fleet, and the build's own configuration "
                 "names the folder of that fleet's public files (fleet-ca.crt, release/release.pem, release/spare.pem)")
    dst = os.path.join(d.getVar("D") + d.getVar("datadir"), "ivx", "trust")
    def text(f):
        with open(os.path.join(src, f), "rb") as fh:
            t = fh.read().decode("ascii", "strict")
        if "PRIVATE KEY" in t:
            bb.fatal("IVX_FLEET_TRUST_DIR/%s holds a private key: nothing but public files goes into an image" % f)
        return t
    wanted = {"fleet-ca.crt": "-----BEGIN CERTIFICATE-----", "release/release.pem": "-----BEGIN PUBLIC KEY-----",
              "release/spare.pem": "-----BEGIN PUBLIC KEY-----"}
    seen = {}
    for f in d.getVar("IVX_FLEET_TRUST_FILES").split():
        if not os.path.isfile(os.path.join(src, f)):
            bb.fatal("IVX_FLEET_TRUST_DIR has no %s (the update client's list names both release keys)" % f)
        t = text(f)
        if not t.lstrip().startswith(wanted[f]):
            bb.fatal("IVX_FLEET_TRUST_DIR/%s is no %s" % (f, wanted[f].strip("-").lower()))
        seen[f] = t
    if seen["release/release.pem"].strip() == seen["release/spare.pem"].strip():
        bb.fatal("IVX_FLEET_TRUST_DIR: the spare is the release key itself")
    if os.path.isfile(os.path.join(src, "shell-ca.pub")):
        seen["shell-ca.pub"] = text("shell-ca.pub")
    for f, t in seen.items():
        os.makedirs(os.path.dirname(os.path.join(dst, f)), exist_ok=True)
        with open(os.path.join(dst, f), "w") as fh:
            fh.write(t)
        os.chmod(os.path.join(dst, f), 0o444)
}
FILES:${PN} = "${datadir}/ivx/trust"
