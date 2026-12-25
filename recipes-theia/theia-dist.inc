# Theia's own packages, as theia builds them (`bazel build --config=agl
# //packaging/theia:rpms`, the image's SDK as toolchain), taken unchanged: the
# image carries the same files the device's later RPM updates replace.
# THEIA_DIST: theia-dist/{rpm,ota,manifest} next to the build (set in local.conf).
THEIA_DIST ??= "${TOPDIR}/../theia-dist"
THEIA_RPM_RELEASE ??= "1"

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
