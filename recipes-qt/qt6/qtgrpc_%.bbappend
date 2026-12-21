# qtgrpc-native is built on this host (AGL's sstate mirror has no qtgrpc), but
# its qtbase-native comes prebuilt from AGL's mirror, made with a newer host
# GCC: Qt6Targets.cmake there passes -ftrivial-auto-var-init=pattern, which the
# build host's GCC 11 rejects. Drop the flag from THIS recipe's sysroot copy only
# (sed -i writes a new file, so the shared hardlinked copy is not touched). The
# flag is a hardening option for the host tools (qtprotobufgen, qtgrpcgen); the
# target build uses the cross GCC 15 and keeps it.
do_configure:prepend:class-native() {
    # (in a native recipe ${libdir} already lies inside the native sysroot)
    f=${libdir}/cmake/Qt6/Qt6Targets.cmake
    if [ -f "$f" ] && ! ${BUILD_CXX} -ftrivial-auto-var-init=pattern -x c++ -c -o /dev/null /dev/null 2>/dev/null; then
        sed -i 's/;-ftrivial-auto-var-init=pattern;/;/' "$f"
        grep -q -- -ftrivial-auto-var-init "$f" && bbfatal "could not drop -ftrivial-auto-var-init from $f"
    fi
}
