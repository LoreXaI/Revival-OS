#!/bin/bash
set -euo pipefail

[[ $# -eq 4 || ( $# -eq 5 && ( $5 == --usb-root || $5 == --usb-root-auto || $5 == --usb-maintenance ) ) ]] || {
    echo 'Usage: build-busybox.sh BUSYBOX_TAR BASE_CONFIG ARM_CROSS_PREFIX NEW_OUTPUT [--usb-root|--usb-root-auto|--usb-maintenance]' >&2
    exit 2
}
archive=$(realpath "$1")
config=$(realpath "$2")
export CROSS_COMPILE=$(realpath -m "$3")
output=$(realpath -m "$4")
printf '%s  %s\n' 3311dff32e746499f4df0d5df04d7eb396382d7e108bb9250e7b519b837043a4 "$archive" | sha256sum -c -
mkdir "$output"
tar xf "$archive" -C "$output"
cd "$output/busybox-1.37.0"
cp "$config" .config
features=(INSMOD LSMOD BLKID)
if [[ $# -eq 5 ]]; then
    features+=(FEATURE_BLKID_TYPE FEATURE_VOLUMEID_EXT FEATURE_READLINK_FOLLOW MKNOD SWITCH_ROOT)
fi
if [[ $# -eq 5 ]]; then
    features+=(RM)
fi
if [[ ${5:-} == --usb-root-auto || ${5:-} == --usb-maintenance ]]; then
    features+=(UMOUNT)
fi
if [[ ${5:-} == --usb-maintenance ]]; then
    features+=(AWK DD MV OD SHA256SUM STAT FEATURE_STAT_FORMAT MKDIR MKTEMP RMDIR SYNC)
fi
for feature in "${features[@]}"; do
    sed -i "s/^# CONFIG_${feature} is not set$/CONFIG_${feature}=y/" .config
done
(set +o pipefail; yes '' | make ARCH=arm oldconfig)
for feature in STATIC "${features[@]}"; do
    grep -Fxq "CONFIG_${feature}=y" .config
done
make -j"${REVIVAL_JOBS:-4}" ARCH=arm busybox
"${CROSS_COMPILE}strip" busybox
cp busybox .config "$output/"
if [[ ${5:-} == --usb-root-auto || ${5:-} == --usb-maintenance ]]; then
    (cd "$output" && sha256sum -- busybox .config > SHA256SUMS)
fi
