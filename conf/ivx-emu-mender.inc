# The emulator's software installation agent: the Mender client only (auth +
# update, systemd), no Mender partition layout, no A/B, no bootloader
# integration. Theia releases and software packages arrive as Mender artifacts
# for the theia-* update modules; the root filesystem is never replaced
# (IVX-PLT-003: the base is image-installed, the product goes through UCM).
# Included by conf/ivx-emu.inc.
MENDER_FEATURES_ENABLE:append = " mender-auth-install mender-update-install mender-systemd"
MENDER_FEATURES_DISABLE:append = " mender-image mender-image-uefi mender-grub mender-uboot"
# The development server on the host (QEMU user net: the host is 10.0.2.2,
# docker.mender.io is mapped to it in the guest's /etc/hosts).
MENDER_SERVER_URL = "https://docker.mender.io"
MENDER_DEVICE_TYPE = "ivx-emu"
MENDER_ARTIFACT_NAME = "ivx-emu-base-0.1"
IMAGE_INSTALL:append = " mender-server-certificate theia-rig ivx-update-modules ivx-unit"
# The fleet's private network: installed and running, joined to nothing (meta-ivx). Of the base, and one of the five that a bundle may bring.
IMAGE_INSTALL:append = " tailscale"
# The security zone, emulated: SoftHSM2 behind pkcs11-provider holds the update client's key, made on the unit; the
# client takes an update only when one of the fleet's two release keys verifies it. The build names the fleet's public
# files in its own configuration: IVX_FLEET_TRUST_DIR (recipes-ivx/ivx-fleet-trust).
IMAGE_INSTALL:append = " ivx-zone"
# The client goes to its server when a person asked for it (Sync_Enter_05_ivx_consent), woken by a signal; by itself it would only be
# turned back each time, with two errors in the journal. The inventory goes by ivx-update-inventory.timer.
MENDER_UPDATE_POLL_INTERVAL_SECONDS = "86400"
MENDER_INVENTORY_POLL_INTERVAL_SECONDS = "86400"
# The users of plugins that are units of their own are in the base, whichever of the plugins a bundle brings.
IMAGE_INSTALL:append = " ivx-service-users"
# AGL assigns system users static ids: theia (the supervisor's account) is 910.
USERADD_UID_TABLES:append = " files/ivx-passwd"
USERADD_GID_TABLES:append = " files/ivx-group"
