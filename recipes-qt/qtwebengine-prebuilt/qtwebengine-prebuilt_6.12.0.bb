# Qt WebEngine for the emulator image: Qt's own published build, not compiled here.
#
# meta-qt6 has the recipe that builds it, a whole Chromium. For the emulator that buys nothing: The Qt
# Company publishes the same version for Linux x86-64 and arm64 (the installer repository, from which ivx-hmi's host
# build takes the rest of Qt), and it loads against the image's Qt 6.12.0. It stands in for meta-qt6's
# qtwebengine by name (conf/layer.conf). The arm64 one is built for Ubuntu 24.04 and links six more libraries.
#
# Three things are bridged:
#   - it links X11, which this image does not have: files/no-x11.c has the names and answers as where no
#     X server is (it is asked once, when a video plays: a wrong answer there ended the whole System UI);
#   - libGL is linked and not used (the image's Qt is OpenGL ES): the entry is taken out;
#   - its helper process names /lib64's loader: it gets the image's.
SUMMARY = "Qt WebEngine, Qt's published build for Linux"
HOMEPAGE = "https://doc.qt.io/qt-6/qtwebengine-index.html"
LICENSE = "LGPL-3.0-only & BSD-3-Clause"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/LGPL-3.0-only;md5=bfccfe952269fff2b407dd11f2f3083b"

QT_HOST = "linux_x64"
QT_HOST:aarch64 = "linux_arm64"
QT_PACKAGE = "x86_64/extensions.qtwebengine.${QT_VER}.linux_gcc_64"
QT_PACKAGE:aarch64 = "arm64/extensions.qtwebengine.${QT_VER}.linux_gcc_arm64"
QT_ARCHIVE = "6.12.0-0-202607081027qtwebengine-Linux-RHEL_9_6-GCC-Linux-RHEL_9_6-X86_64.7z"
QT_ARCHIVE:aarch64 = "6.12.0-0-202607081027qtwebengine-Linux-Ubuntu_24_04-GCC-Linux-Ubuntu_24_04-AARCH64.7z"
QT_SUM = "05c476fcd217d7eab5657d19791849bdff5770acfb87086690c679c7c8c92f84"
QT_SUM:aarch64 = "25056c8f08a7b60ac41f4d56a5ff9245703830c860ba73f257e08c0ad362776e"
QT_VER = "${@d.getVar('PV').replace('.', '')}"
SRC_URI = "https://download.qt.io/online/qtsdkrepository/${QT_HOST}/extensions/qtwebengine/${QT_VER}/${QT_PACKAGE}/${QT_ARCHIVE};unpack=0;name=qt \
    file://no-x11.c"
SRC_URI[qt.sha256sum] = "${QT_SUM}"
S = "${UNPACKDIR}"

COMPATIBLE_HOST = "(x86_64|aarch64).*-linux"
COMPATIBLE_HOST:libc-musl = "null"

inherit qt6-paths linuxloader

DEPENDS = "cmake-native patchelf-native qtbase qtdeclarative qtwebchannel qtpositioning \
    nss nspr dbus fontconfig freetype expat libxkbcommon alsa-lib zlib udev virtual/libgbm"
DEPENDS:append:aarch64 = " snappy libopus libwebp minizip lcms"
PROVIDES = "qtwebengine"
RPROVIDES:${PN} = "qtwebengine"
RPROVIDES:${PN}-dev = "qtwebengine-dev"

X11 = "libxcb-dri3.so.0 libX11.so.6 libXcomposite.so.1 libXdamage.so.1 libXext.so.6 libXfixes.so.3 \
    libXrandr.so.2 libXtst.so.6 libxcb.so.1 libxkbfile.so.1"

do_configure[noexec] = "1"
do_compile() {
    rm -rf ${B}/qt && mkdir -p ${B}/qt && cd ${B}/qt
    cmake -E tar xf ${UNPACKDIR}/${QT_ARCHIVE}
    ${CC} ${CFLAGS} ${LDFLAGS} -w -fPIC -shared -Wl,-soname,libqtwebengine-no-x11.so.0 \
        -o ${B}/libqtwebengine-no-x11.so.0 ${UNPACKDIR}/no-x11.c
    core=lib/libQt6WebEngineCore.so.${PV}
    for f in ${X11} libGL.so.1; do
        readelf -d $core | grep -q "\[$f\]" || bbfatal "$core does not name $f any more: look at the X11 list"
        set -- "$@" --remove-needed $f
    done
    # The engine resolves every name when it is loaded: one that is missing here ends the program that loads it.
    names() { readelf -Ws --dyn-syms $1 | awk -v want=$2 '($7 == "UND") == want && $8 ~ /^(_X[A-Z]|X[a-zA-Z]|xcb_|glX)/ && $8 !~ /^XML_/ { sub("@.*", "", $8); print $8 }' | sort -u; }
    names $core 1 > ${B}/asked
    names ${B}/libqtwebengine-no-x11.so.0 0 > ${B}/answered
    missing=$(comm -23 ${B}/asked ${B}/answered)
    [ -z "$missing" ] || bbfatal "no-x11.c has not:" $missing
    patchelf "$@" --add-needed libqtwebengine-no-x11.so.0 $core
    for l in lib/libQt6WebEngineQuick.so.${PV} libexec/QtWebEngineProcess qml/QtWebEngine/libqtwebenginequickplugin.so; do
        ! readelf -d $l | grep -q "\[libGL.so.1\]" || patchelf --remove-needed libGL.so.1 $l
    done
    patchelf --set-interpreter ${@get_linuxloader(d)} libexec/QtWebEngineProcess
}

do_install() {
    install -d ${D}${libdir} ${D}${QT6_INSTALL_LIBEXECDIR} ${D}${QT6_INSTALL_DATADIR}/resources \
        ${D}${QT6_INSTALL_TRANSLATIONSDIR} ${D}${QT6_INSTALL_QMLDIR} ${D}${includedir} ${D}${libdir}/cmake \
        ${D}${libdir}/metatypes ${D}${QT6_INSTALL_SBOMDIR}
    install -m 0755 ${B}/libqtwebengine-no-x11.so.0 ${D}${libdir}/
    cd ${B}/qt
    for m in WebEngineCore WebEngineQuick WebEngineQuickDelegatesQml; do
        install -m 0755 lib/libQt6$m.so.${PV} ${D}${libdir}/
        ln -s libQt6$m.so.${PV} ${D}${libdir}/libQt6$m.so.6
        ln -s libQt6$m.so.6 ${D}${libdir}/libQt6$m.so
    done
    install -m 0755 libexec/QtWebEngineProcess ${D}${QT6_INSTALL_LIBEXECDIR}/
    install -m 0644 resources/* ${D}${QT6_INSTALL_DATADIR}/resources/
    cp -r --no-preserve=ownership translations/qtwebengine_locales ${D}${QT6_INSTALL_TRANSLATIONSDIR}/
    cp -r --no-preserve=ownership qml/QtWebEngine ${D}${QT6_INSTALL_QMLDIR}/
    for m in WebEngineCore WebEngineQuick WebEngineQuickDelegatesQml; do
        [ ! -d include/Qt$m ] || cp -r --no-preserve=ownership include/Qt$m ${D}${includedir}/
        for c in lib/cmake/Qt6$m lib/cmake/Qt6${m}Private; do
            [ ! -d $c ] || cp -r --no-preserve=ownership $c ${D}${libdir}/cmake/
        done
    done
    cp --no-preserve=ownership metatypes/*webengine* ${D}${libdir}/metatypes/
    cp --no-preserve=ownership sbom/qtwebengine-* ${D}${QT6_INSTALL_SBOMDIR}/
    # Qt's folders lie in ${libdir} here; and the dictionary tool is a program of the build host, not wanted.
    find ${D}${libdir}/cmake -name '*.cmake' -exec sed -i \
        -e 's,{_IMPORT_PREFIX}/\./\(metatypes\|mkspecs\|qml\|plugins\)/,{_IMPORT_PREFIX}/lib/\1/,g' \
        -e 's,{_IMPORT_PREFIX}/\(metatypes\|mkspecs\|qml\|plugins\)/,{_IMPORT_PREFIX}/lib/\1/,g' \
        -e 's,^set(__qt_WebEngineCore_tool_deps .*,set(__qt_WebEngineCore_tool_deps ""),' {} +
}

INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_SYSROOT_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
INSANE_SKIP:${PN} = "already-stripped ldflags textrel"

# The image takes the engine and one language; the others and the developer's tools are there to be asked for.
PACKAGES = "${PN}-devtools ${PN} ${PN}-locales ${PN}-dev"
FILES:${PN}-devtools = "${QT6_INSTALL_DATADIR}/resources/*devtools*"
FILES:${PN}-locales = "${QT6_INSTALL_TRANSLATIONSDIR}/qtwebengine_locales/*.pak"
FILES:${PN} = "${libdir}/lib*.so.* ${QT6_INSTALL_LIBEXECDIR} ${QT6_INSTALL_DATADIR}/resources ${QT6_INSTALL_QMLDIR} \
    ${QT6_INSTALL_TRANSLATIONSDIR}/qtwebengine_locales/en-US.pak"
FILES:${PN}-dev = "${includedir} ${libdir}/lib*.so ${libdir}/cmake ${libdir}/metatypes ${QT6_INSTALL_SBOMDIR}"
RDEPENDS:${PN} = "qtwebchannel qtwebchannel-qmlplugins qtpositioning"
