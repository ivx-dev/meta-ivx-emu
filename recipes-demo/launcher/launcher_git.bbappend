# The AGL launcher as an IVX side package: not in the image, installed later
# through the software installation agent (Mender, artifact type rpm). The
# emulator's shell is ivx-shell, not AGL's homescreen, so the launcher no
# longer requires homescreen; it starts as an ordinary application that
# ivx-shell activates.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
PR:append = ".ivx1"
RDEPENDS:${PN}:remove = "homescreen"
