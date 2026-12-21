# The local Mender server's certificate (the Mender OSS compose's own
# docker.mender.io certificate, self-signed and public; a development server only).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://server.crt"
