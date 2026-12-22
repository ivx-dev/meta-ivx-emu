# The AGL launcher as an IVX side package: not in the image, installed later
# through the software installation agent (Mender, artifact type rpm). The
# shell is the IVX System UI, not AGL's homescreen, so the launcher no
# longer requires homescreen; it starts as an ordinary application, which
# nothing shows until the System UI places applications (UI-P07).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
PR:append = ".ivx1"
RDEPENDS:${PN}:remove = "homescreen"
