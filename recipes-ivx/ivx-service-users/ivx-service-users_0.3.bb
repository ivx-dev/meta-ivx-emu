SUMMARY = "The users and groups of plugins that are systemd units of their own"
DESCRIPTION = "The phone and Android Auto run as users of their own, for D-Bus and the kernel tell who may by the user. Their \
packages come with a bundle, one without the other; the users are the base's, for a unit that names a group which is not there does not \
start, and the phone's unit names Android Auto's group (its hand-over socket). They have no login and own nothing until those packages come. \
Android Auto has three: its plugin's process, its engine (whose alone the certificate's key is) and its bridge. \
The group ivx-projection is for Android Auto's frames alone: its bridge makes their socket, the shell reads it. \
A package that needs them asks for this one: into a base without it such a bundle does not go."
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

# The name is not ivx-plugin-... nor ivx-...-system: those are the application's, and an empty base (IVX_BARE) is made without them.
inherit useradd
# Static ids in files/ivx-passwd and files/ivx-group.
USERADD_PACKAGES = "${PN}"
GROUPADD_PARAM:${PN} = "--system ivx-phone; --system ivx-android-auto; --system ivx-android-auto.engine; --system ivx-android-auto.bridge; --system ivx-projection; --system ivx-update; --system theia"
USERADD_PARAM:${PN} = "--system --gid ivx-phone --no-create-home --home-dir /nonexistent --shell /sbin/nologin ivx-phone; \
                       --system --gid ivx-android-auto --no-create-home --home-dir /nonexistent --shell /sbin/nologin ivx-android-auto; \
                       --system --gid ivx-android-auto.engine --no-create-home --home-dir /nonexistent --shell /sbin/nologin ivx-android-auto.engine; \
                       --system --gid ivx-android-auto.bridge --no-create-home --home-dir /nonexistent --shell /sbin/nologin ivx-android-auto.bridge; \
                       --system --gid theia --no-create-home --home-dir /opt/theia --shell /sbin/nologin theia"
# Who may ask for the car's software (/run/ivx-update, ivx-update-modules): UCM, which Theia's supervisor runs as theia, like all of its children.
GROUPMEMS_PARAM:${PN} = "--group ivx-update --add theia"
S = "${UNPACKDIR}"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
ALLOW_EMPTY:${PN} = "1"
