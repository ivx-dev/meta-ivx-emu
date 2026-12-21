# The unprivileged service account, as theia's postinst creates it (static id 910
# in files/ivx-passwd and files/ivx-group: AGL assigns system users static ids).
# Every recipe that owns files as theia declares it, so its packaging sees the user.
inherit useradd
USERADD_PACKAGES = "${PN}"
GROUPADD_PARAM:${PN} = "--system theia"
USERADD_PARAM:${PN} = "--system --gid theia --no-create-home --home-dir /opt/theia --shell /sbin/nologin theia"
