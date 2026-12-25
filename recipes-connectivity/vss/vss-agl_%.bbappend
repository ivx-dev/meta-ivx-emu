FILESEXTRAPATHS:prepend := "${THISDIR}/vss-agl:"
SRC_URI += "file://ivx_air_overlay.vspec"
VSPEC_JSON_OPTS:append = " -l ${UNPACKDIR}/ivx_air_overlay.vspec"
