# The emulator's software installation agent: the Mender client only (auth +
# update, systemd), no Mender partition layout, no A/B, no bootloader
# integration. Theia releases and software packages arrive as Mender artifacts
# for the theia-* update modules; the root filesystem is never replaced
# (IVX-PLT-003: the base is image-installed, the product goes through UCM).
# Include from local.conf:  require conf/ivx-emu-mender.inc
MENDER_FEATURES_ENABLE:append = " mender-auth-install mender-update-install mender-systemd"
MENDER_FEATURES_DISABLE:append = " mender-image mender-image-uefi mender-grub mender-uboot"
# The development server on the host (QEMU user net: the host is 10.0.2.2,
# docker.mender.io is mapped to it in the guest's /etc/hosts).
MENDER_SERVER_URL = "https://docker.mender.io"
MENDER_DEVICE_TYPE = "ivx-emu"
MENDER_ARTIFACT_NAME = "ivx-emu-base-0.1"
IMAGE_INSTALL:append = " mender-server-certificate theia-rig ivx-update-modules"
# The Mender client polls fast in development.
MENDER_UPDATE_POLL_INTERVAL_SECONDS = "60"
MENDER_INVENTORY_POLL_INTERVAL_SECONDS = "300"
# AGL assigns system users static ids: theia (the supervisor's account) is 910.
USERADD_UID_TABLES:append = " files/ivx-passwd"
USERADD_GID_TABLES:append = " files/ivx-group"
