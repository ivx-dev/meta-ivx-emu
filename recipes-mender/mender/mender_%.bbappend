# meta-mender merges a mender.conf of SRC_URI into the one it generates (do_prepare_mender_conf):
# - the update client's key is in the security zone's engine, named by a pkcs11: URI (OpenSSL's pkcs11-provider; the
#   OpenSSL config and SoftHSM2's come from ivx-zone's drop-in for mender-authd);
# - an update is taken only when one of the fleet's two release keys verifies it (the working key and the spare, laid
#   into trust/ from the image). MENDER_ARTIFACT_VERIFY_KEY stays unset: the client refuses both forms at once.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://mender.conf"
python () {
    if d.getVar("MENDER_ARTIFACT_VERIFY_KEY"):
        bb.fatal("MENDER_ARTIFACT_VERIFY_KEY is set: this layer gives the client a list of the fleet's two release keys (ArtifactVerifyKeys)")
}
SRC_URI += "file://ivx-quiet.conf"
do_install:append() {
    install -D -m 0644 ${UNPACKDIR}/ivx-quiet.conf ${D}${systemd_system_unitdir}/mender-authd.service.d/ivx-quiet.conf
}
FILES:mender-auth += "${systemd_system_unitdir}/mender-authd.service.d"
