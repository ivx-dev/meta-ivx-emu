DESCRIPTION:append = " With ivx-flexgw-sim, which plays the car: for an emulator or a bench, never for a car."

# The emulator image: QtGrpc for the Qt viewer of Nina's panel (panel.v1),
# USB tools to see the emulated dials, and the WebP image plugin for her scenes.
# The PipeWire tools (pw-dump, pw-cli; AGL builds PipeWire without pw-cat and so
# without pw-record and pw-play) to see and measure the
# audio graph AUD drives; the emulator's HDA card is the sink (vm.py audio).
IMAGE_INSTALL:append = " qtgrpc qtgrpc-qmlplugins usbutils qtimageformats-plugins ${IVX_LAB_GUEST} ivx-flexgw-sim \
    pipewire-tools ivx-panel-turn ${IVX_LTE}"
# The emulator's guest has its Databroker on the machine's own port; a board has only the pictures of its screen.
IVX_LAB_GUEST = "ivx-emu-capture"
IVX_LAB_GUEST:qemux86-64 = "ivx-emu-guest"

# An LTE stick: many come as a CD drive until they are told to be a modem (usb-modeswitch), oFono drives it, connman takes its way when there is neither
# cable nor Wi-Fi. The access point's name is looked up by the card's operator. No ModemManager: one of the two can have a modem, and the phone needs oFono.
IVX_LTE = "ofono usb-modeswitch usb-modeswitch-data mobile-broadband-provider-info"

# Nina: her core with her rules, her view in the System UI, and a question typed on a shell. She
# has no key: until one is put in she runs and does not talk.
IMAGE_INSTALL:append = " nina-car-core ivx-nina-view nina-car-try ${@'nina-car-daynight' if d.getVar('IVX_VEHICLE_BROKER') else ''}"

# For a test account, on the machine that builds: IVX_NINA_PROVISION is a folder, IVX_NINA_FILES the files in it that Nina gets, by their
# places in her own .config. Both are set in the build's local configuration alone, and no other file is looked at. No package, so that
# neither a feed nor the shared state has a copy. Such an image is a secret: whoever has it has the account.
IVX_NINA_PROVISION ??= ""
IVX_NINA_FILES ??= ""
ROOTFS_POSTPROCESS_COMMAND:append = "${@' ivx_nina_provision;' if d.getVar('IVX_NINA_PROVISION') else ''}"
do_rootfs[file-checksums] += "${@' '.join(d.getVar('IVX_NINA_PROVISION') + '/' + f + ':True' for f in d.getVar('IVX_NINA_FILES').split()) if d.getVar('IVX_NINA_PROVISION') else ''}"
ivx_nina_provision() {
    [ -z "${IVX_KEYLESS}" ] && [ ! -e /etc/ivx/keyless ] || bbfatal "this machine builds without keys, and is told of some"
    home=${IMAGE_ROOTFS}${localstatedir}/lib/nina
    ids=$(awk -F: '$1 == "nina" {print $3 ":" $4}' ${IMAGE_ROOTFS}${sysconfdir}/passwd)
    [ -n "$ids" ] || bbfatal "no user nina in the image"
    [ -n "${IVX_NINA_FILES}" ] || bbfatal "IVX_NINA_PROVISION is set and IVX_NINA_FILES is not"
    install -d -m 0700 $home $home/.config
    for f in ${IVX_NINA_FILES}; do
        if [ -f ${IVX_NINA_PROVISION}/$f ]; then
            install -d -m 0700 $home/.config/$(dirname $f)
            install -m 0600 ${IVX_NINA_PROVISION}/$f $home/.config/$f
            bbnote "provisioned: $f"
        else
            bbwarn "not there, left out: $f"
        fi
    done
    chown -R $ids $home
}

# Theia's own judgement of our plugins' files, with the image's own loader: a file it would refuse in the car, or a program
# that is not in the image, ends the build here.
ROOTFS_POSTPROCESS_COMMAND:append = " ivx_theia_tree_check;"
IVX_LOADER = "${IMAGE_ROOTFS}/usr/lib/ld-linux-x86-64.so.2"
IVX_LOADER:aarch64 = "qemu-aarch64 -L ${IMAGE_ROOTFS} ${IMAGE_ROOTFS}/usr/lib/ld-linux-aarch64.so.1"
do_rootfs[depends] += "qemu-native:do_populate_sysroot"
ivx_theia_tree_check() {
    # The folder as the car has it; the checker puts the root before it. One that is not there is "good" to it: so count.
    files=$(ls ${IMAGE_ROOTFS}/usr/lib/theia/tree.d | grep -c '^ivx-.*[.]json$' || true)
    out=$(PSEUDO_UNLOAD=1 ${IVX_LOADER} --library-path ${IMAGE_ROOTFS}/usr/lib \
        ${IMAGE_ROOTFS}/opt/theia/bin/theia-tree check ${IMAGE_ROOTFS}/opt/theia/config/executor.json \
        /usr/lib/theia/tree.d ${IMAGE_ROOTFS} 2>&1) || bbfatal "Theia refuses a file of its tree: $out"
    taken=$(echo "$out" | grep -c '^taken *ivx-' || true)
    [ "$files" -gt 0 ] && [ "$files" = "$taken" ] || bbfatal "$files plugins' files, $taken taken: $out"
    # A plugin with a process and nothing that starts it would be in the car and never run: its file of the tree, or a unit of
    # systemd that runs a program of the plugin's own folder and is enabled (Google's, which has a user of its own).
    for d in ${IMAGE_ROOTFS}${libexecdir}/ivx/*/; do
        plugin=$(basename $d)
        [ ! -f ${IMAGE_ROOTFS}/usr/lib/theia/tree.d/ivx-$plugin.json ] || continue
        started=
        for unit in $(grep -l "^ExecStart=${libexecdir}/ivx/$plugin/" ${IMAGE_ROOTFS}${systemd_system_unitdir}/*.service || true); do
            [ -z "$(find ${IMAGE_ROOTFS}${sysconfdir}/systemd/system -path "*.wants/$(basename $unit)")" ] || started=$unit
        done
        [ -n "$started" ] || bbfatal "nothing starts the plugin in $d"
    done
    bbnote "$out"
}

# What of the image is the application, and comes and goes with a bundle: the shell, the audio service and its settings, Nina, every
# plugin, the installer, and what plays the car's part for them. ivx-flexgw-sim is not of it: it is the emulator's car itself.
IVX_APPLICATION = "ivx-(audiod|config-[a-z0-9-]*|system-ui|nina-view|vehicle-domains|dials|(vehicle|weather|dials)-standin|(manual|diagnostics)-stand-in|plugin-[a-z-]*|android-auto-(engine|bridge)|[a-z-]+-system(-set)?)|nina-(car|wake)[a-z-]*|wireplumber-config-ivx-aud"

# IVX_BARE = "1": a unit as it leaves the factory's first step, with nothing of the application: AGL with its compositor, KUKSA, Theia,
# Mender's client. The application comes over the air as its first bundle, with Qt and every library that it alone asks for. The whole
# image is made and judged first; then scripts/bare-set says what goes, and whatever of the base still asks for it ends the build.
# AGL's Qt demonstration goes too, and for good. Beside the image is IMAGE_NAME.first-bundle: that first bundle.
IVX_BARE ??= "0"
IVX_BARE_ALSO = "qtgrpc qtgrpc-qmlplugins qtimageformats-plugins"
IVX_BARE_KEEP = "agl-compositor kuksa-databroker theia-rig theia-services ivx-etcd mender-update mender-auth ivx-update-modules ivx-unit ivx-zone ivx-service-users \
    ivx-flexgw-sim ${IVX_LAB_GUEST} ${IVX_LTE} ivx-panel-turn tailscale ${@'ivx-data' if d.getVar('IVX_DATA_PARTITION') == '1' else ''}"
IVX_BARE_SET := "${@os.path.normpath(d.getVar('THISDIR') + '/../../scripts/bare-set')}"
do_rootfs[file-checksums] += "${IVX_BARE_SET}:True"
ROOTFS_POSTPROCESS_COMMAND:append = "${@' ivx_bare;' if d.getVar('IVX_BARE') == '1' else ''}"
ivx_bare() {
    rpm="rpm --root ${IMAGE_ROOTFS} --dbpath ${localstatedir}/lib/rpm"
    first=${IMGDEPLOYDIR}/${IMAGE_NAME}.first-bundle
    python3 ${IVX_BARE_SET} ${IMAGE_ROOTFS} '${IVX_APPLICATION}' ${IVX_BARE_ALSO} -- ${IVX_BARE_KEEP} > ${T}/bare-set || bbfatal "bare-set does not say what goes"
    ivx_bundle_folder image-$(echo ${IMAGE_NAME} | sed 's/.*[^0-9]\([0-9]\{14\}\).*/\1/')-first $first $(sed -n 's/^first //p' ${T}/bare-set)
    gone=$(cut -d' ' -f2 ${T}/bare-set)
    files=$($rpm -ql $gone)
    out=$($rpm -e --noscripts $gone 2>&1) || bbfatal "the base asks for what a bare image has not: $out"
    for f in $files; do
        case $f in
            */ivx/vehicle/*.scope) rm -f ${IMAGE_ROOTFS}${f%.scope}.token ;;
            ${systemd_system_unitdir}/*.*) find ${IMAGE_ROOTFS}${sysconfdir}/systemd/system -name $(basename $f) -type l -delete ;;
        esac
    done
    out=$(python3 ${IVX_PLUGIN_USERS} ${IMAGE_ROOTFS} --remove 2>&1) || bbfatal "the plugins' users: $out"       # the car makes them with the bundle
    out=$($rpm -U --test --ignoresize --ignorearch $first/*.rpm 2>&1) || bbfatal "the first bundle does not go into the bare image: $out"
    bbnote "taken out: $(echo $(cat ${T}/bare-set))"
}

# The image's own bundle, which ivx-bundle goes back to when a later one is not good; without it nothing is installed in the car.
# It is the very package files this image is made of: the shell, the audio service, her core and every plugin, which ask for each
# other's exact build; and the played car and whose each of its domains is, for a plugin may bring a new signal.
IVX_BUNDLE_LIST := "${@os.path.normpath(d.getVar('THISDIR') + '/../../recipes-mender/ivx-update-modules/files/ivx-bundle-list')}"
do_rootfs[file-checksums] += "${IVX_BUNDLE_LIST}:True"
ROOTFS_POSTPROCESS_COMMAND:append = " ivx_own_bundle;"
# ivx_bundle_folder NAME FOLDER PACKAGE...: a bundle of these packages of the image
ivx_bundle_folder() {
    ask="rpm --root ${IMAGE_ROOTFS} --dbpath ${localstatedir}/lib/rpm -q --qf"
    bundle=$1
    to=$2
    shift 2
    install -d $to
    for one in $($ask '%{NAME}/%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm\n' "$@"); do
        file=$(find ${WORKDIR}/oe-rootfs-repo/ -name "${one#*/}" | head -n 1)
        [ -n "$file" ] || bbfatal "the image has $one and the build no file of it"
        cp $file $to/
        chmod 0644 $to/${one#*/}
    done
    sh ${IVX_BUNDLE_LIST} $bundle "$($ask '%{VERSION}' theia-runtime)" "$($ask '%{VERSION}' qtbase)" $to || bbfatal "the image's own bundle has no list"
}
ivx_own_bundle() {
    ask="rpm --root ${IMAGE_ROOTFS} --dbpath ${localstatedir}/lib/rpm -q --qf"
    to=${IMAGE_ROOTFS}${localstatedir}/lib/ivx/bundles
    name=image-$(echo ${IMAGE_NAME} | sed 's/.*[^0-9]\([0-9]\{14\}\).*/\1/')
    if [ "${IVX_BARE}" = 1 ]; then     # nothing is a state to go back to as well
        install -d $to
        printf 'current nothing\nformer -\n' > $to/state
        chown -R root:root ${IMAGE_ROOTFS}${localstatedir}/lib/ivx/bundles
        return 0
    fi
    ivx_bundle_folder $name $to/$name $($ask '%{NAME}\n' -a | grep -xE '${IVX_APPLICATION}')
    to=${IMAGE_ROOTFS}${localstatedir}/lib/ivx/bundles
    for d in ${IMAGE_ROOTFS}${datadir}/ivx/plugins/*/; do        # one that is not in it could not be laid again
        p=$($ask '%{NAME}' -f ${datadir}/ivx/plugins/$(basename $d))
        grep -q "^package $p " $to/$name/bundle || bbfatal "the plugin $(basename $d) ($p) is not in the image's own bundle"
    done
    printf 'current %s\nformer -\n' $name > $to/state
    chown -R root:root ${IMAGE_ROOTFS}${localstatedir}/lib/ivx/bundles
    bbnote "$(grep -c '^package ' $to/$name/bundle) packages in $name: $(du -sk $to/$name | cut -f1) KiB"
}

# Mender's client asks a service outside where the car is and tells its server the town: a car's place goes nowhere.
ROOTFS_POSTPROCESS_COMMAND:append = " ivx_no_place;"
ivx_no_place() {
    rm -f ${IMAGE_ROOTFS}${datadir}/mender/inventory/mender-inventory-geo
    # Mender's own way to write a whole system into a second partition: a unit has none, and an update by it would fail.
    rm -f ${IMAGE_ROOTFS}${datadir}/mender/modules/v3/rootfs-image
}

# AGL's demonstration lets root in with no password, at the console and by SSH from anywhere. A unit stands in somebody's network: nobody
# has a password here, and by SSH enters who has a key that the unit's own pack names (ivx-unit). The build ends if that is not so.
IMAGE_FEATURES:remove = "allow-empty-password empty-root-password allow-root-login debug-tweaks"
ROOTFS_POSTPROCESS_COMMAND:append = " ivx_closed_login;"
ivx_closed_login() {
    for f in allow-empty-password empty-root-password allow-root-login debug-tweaks; do
        case " ${IMAGE_FEATURES} " in *" $f "*) bbfatal "an open login: the image's feature $f" ;; esac
    done
    open=$(awk -F: '$2 == "" {print $1}' ${IMAGE_ROOTFS}${sysconfdir}/shadow; awk -F: '$2 == "" {print $1}' ${IMAGE_ROOTFS}${sysconfdir}/passwd)
    [ -z "$open" ] || bbfatal "an account with an empty password:" $open
    awk -F: '$1 == "root" && $2 ~ /^[*!]/ {n = 1} END {exit !n}' ${IMAGE_ROOTFS}${sysconfdir}/shadow || bbfatal "root has a password"
    [ -f ${IMAGE_ROOTFS}${sysconfdir}/ssh/sshd_config.d/10-ivx-login.conf ] || bbfatal "SSH has no rule of who enters"
    wrong=$(grep -rhiE '^[[:space:]]*(PermitEmptyPasswords|PasswordAuthentication|PermitRootLogin)[[:space:]]+yes' ${IMAGE_ROOTFS}${sysconfdir}/ssh || true)
    [ -z "$wrong" ] || bbfatal "SSH lets in without a key: $wrong"
    keys=$(find ${IMAGE_ROOTFS} -xdev \( -name authorized_keys -o -path '*/etc/ssh/ivx-keys/*' \) -type f)
    [ -z "$keys" ] || bbfatal "the image brings a key that enters: $keys"
}

# The clock on the screen shows the hour of the place where the image is built and tried.
IVX_ZONE = "${@os.path.realpath('/etc/localtime').partition('/zoneinfo/')[2]}"
ROOTFS_POSTPROCESS_COMMAND:append = "${@' ivx_zone;' if d.getVar('IVX_ZONE') else ''}"
ivx_zone() {
    [ -f ${IMAGE_ROOTFS}${datadir}/zoneinfo/${IVX_ZONE} ] || bbfatal "no time zone ${IVX_ZONE} in the image"
    ln -sfn ${datadir}/zoneinfo/${IVX_ZONE} ${IMAGE_ROOTFS}${sysconfdir}/localtime
    echo ${IVX_ZONE} > ${IMAGE_ROOTFS}${sysconfdir}/timezone
}

# The name that Mender's client says to its server: the image's own, as its bundle is called where it has one. The client takes it from this file at
# its first start; meta-mender makes it only for its own partitions, and without it the server reads "unknown".
do_rootfs[depends] += "mender-artifact-native:do_populate_sysroot"
ROOTFS_POSTPROCESS_COMMAND:append = " ivx_mender_name;"
ivx_mender_name() {
    name=image-$(echo ${IMAGE_NAME} | sed 's/.*[^0-9]\([0-9]\{14\}\).*/\1/')
    mender-artifact write bootstrap-artifact --artifact-name $name --provides "rootfs-image.version:$name" --clears-provides "rootfs-image.*" \
        --compatible-types ${MENDER_DEVICE_TYPE} --version 3 --output-path ${IMAGE_ROOTFS}${localstatedir}/lib/mender/bootstrap.mender ||
        bbfatal "no bootstrap artifact"
    chmod 0400 ${IMAGE_ROOTFS}${localstatedir}/lib/mender/bootstrap.mender
}

# The image's own files of the packages that a bundle may bring (ivx-bundle, OF_IMAGE): the way back from the first bundle that has one.
# They are the very files this image was made of.
ROOTFS_POSTPROCESS_COMMAND:append = " ivx_image_packages;"
ivx_image_packages() {
    ask="rpm --root ${IMAGE_ROOTFS} --dbpath ${localstatedir}/lib/rpm -q --qf"
    to=${IMAGE_ROOTFS}${datadir}/ivx/image-packages
    install -d $to
    of=$(sed -n 's/^OF_IMAGE="\(.*\)"$/\1/p' ${IMAGE_ROOTFS}${datadir}/mender/modules/v3/ivx-bundle)
    [ -n "$of" ] || bbfatal "ivx-bundle names no package of the image (OF_IMAGE)"
    for p in $of; do
        name=$($ask '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm' $p) || bbfatal "the image has no $p"
        file=$(find ${WORKDIR}/oe-rootfs-repo/ -name "$name" | head -n 1)
        [ -n "$file" ] || bbfatal "the image has $name and the build no file of it"
        [ "$(rpm -qp --qf '%{SHA256HEADER}' $file)" = "$($ask '%{SHA256HEADER}' $p)" ] || bbfatal "$name is not the one that the image has"
        install -m 0644 $file $to/$p.rpm
    done
    [ "$(ls $to | wc -l)" = "$(echo $of | wc -w)" ] || bbfatal "not the packages that ivx-bundle names ($of): $(ls $to)"
    chown -R root:root $to
}

# What grows in a car goes to the data partition (ivx-data): the five folders move to /data, which wic makes a partition of its own. What is left
# of them is an empty place to mount on, closed to all (0000): without the partition a plugin fails in sight, and nothing lands on the system's.
IVX_DATA_PARTITION ??= "0"
IMAGE_INSTALL:append = "${@' ivx-data' if d.getVar('IVX_DATA_PARTITION') == '1' else ''}"
IMAGE_PREPROCESS_COMMAND:append = "${@' ivx_data_partition;' if d.getVar('IVX_DATA_PARTITION') == '1' else ''}"
ivx_data_partition() {
    lib=${IMAGE_ROOTFS}${localstatedir}/lib
    [ ! -e ${IMAGE_ROOTFS}/data/ivx ] || return 0
    install -d -m 0755 ${IMAGE_ROOTFS}/data
    [ -d $lib/etcd ] || install -d -m 0700 $lib/etcd
    [ -d $lib/dials ] || install -d -m 0750 $lib/dials        # its user comes with the package, whose tmpfiles.d gives it the folder
    [ -d $lib/ivx-plugin-state ] || install -d -m 0755 $lib/ivx-plugin-state
    if [ ! -d $lib/nina ]; then
        install -d -m 0700 $lib/nina
        chown $(awk -F: '$1 == "nina" {print $3 ":" $4}' ${IMAGE_ROOTFS}${sysconfdir}/passwd) $lib/nina
    fi
    for f in ivx nina ivx-plugin-state etcd dials; do
        [ -d $lib/$f ] || bbfatal "no $f in the image: nothing for the data partition"
        mv $lib/$f ${IMAGE_ROOTFS}/data/$f
        install -d -m 0000 -o root -g root $lib/$f
    done
}

# A building machine that is to hold no account's keys at all: it has the file /etc/ivx/keyless, root's own, or IVX_KEYLESS = "1"; nothing unsays the
# file. It does not rely on the keys' not being there: a build that is told of any ends, and so does an image with a file in Nina's .config, wherever
# that lies: this comes after ivx_data_partition has moved her folder. Both are asked as the task runs, for a parsed recipe may be older than the file.
IVX_KEYLESS ??= ""
IMAGE_PREPROCESS_COMMAND:append = " ivx_keyless;"
ivx_keyless() {
    [ -n "${IVX_KEYLESS}" ] || [ -e /etc/ivx/keyless ] || return 0
    [ -z "${IVX_NINA_PROVISION}${IVX_NINA_FILES}" ] || bbfatal "this machine builds without keys, and is told of some"
    for d in ${IMAGE_ROOTFS}${localstatedir}/lib/nina ${IMAGE_ROOTFS}/data/nina; do
        [ ! -d $d/.config ] || [ -z "$(find $d/.config ! -type d)" ] || bbfatal "there is a file in Nina's .config: this machine builds without keys"
    done
}
