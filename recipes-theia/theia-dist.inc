# Theia's own packages, as theia builds them (`bazel build --config=agl
# //packaging/theia:rpms`, the image's SDK as toolchain), taken unchanged: the
# image carries the same files the device's later RPM updates replace.
# THEIA_DIST: theia-dist/{rpm,ota,manifest} next to the build (set in local.conf).
THEIA_DIST ??= "${TOPDIR}/../theia-dist"
THEIA_RPM_RELEASE ??= "1"

# The release a unit shows names the Theia build it came from: r2.g<commit> (0.3.4-r2.g1dbca483.0 on a unit), not r0
# for every build. Two builds both called 0.3.4 hid once that a unit ran a supervisor without a mend. The commit is taken
# from THEIA_DIST's name (theia-dist-<commit>[-arch]) or given as THEIA_COMMIT; without one these recipes are
# skipped, with the reason: a build that needs them stops and says it, one that has no Theia goes on. The "2"
# is the step from r0, so that rpm takes r2.g... as newer than the builds before; Theia itself changes only with a
# whole image, so two r2 builds are never laid over each other.
def theia_commit(d):
    import os, re
    given = d.getVar("THEIA_COMMIT")
    if given:
        return given
    m = re.match(r"theia-dist-([0-9a-f]{7,40})(-[a-z0-9_]+)?$", os.path.basename(os.path.normpath(d.getVar("THEIA_DIST") or "")))
    if not m:
        raise bb.parse.SkipRecipe("THEIA_DIST is not named theia-dist-<commit>: say the Theia commit it was built from with THEIA_COMMIT")
    return m.group(1)
PR = "r2.g${@theia_commit(d)}"

inherit ivx-notices
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

# bitbake unpacks an .rpm itself (rpm2cpio.sh | cpio) into ${UNPACKDIR}/rpm.
SRC_URI = "file://${THEIA_DIST}/rpm/${BPN}-${PV}-${THEIA_RPM_RELEASE}.${THEIA_ARCH}.rpm;subdir=rpm"
S = "${UNPACKDIR}/rpm"

# The architecture as theia's RPMs have it, x86_64 or aarch64, so that a later `rpm -U` of theia's own
# package upgrades this one in place. Each has its own THEIA_DIST.
THEIA_ARCH = "x86_64"
THEIA_ARCH:aarch64 = "aarch64"
PACKAGE_ARCH = "${THEIA_ARCH}"
COMPATIBLE_HOST = "(x86_64|aarch64).*-linux"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

# Built (and stripped) by theia's toolchain with the SDK's own flags.
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
INSANE_SKIP:${PN} = "already-stripped ldflags"
