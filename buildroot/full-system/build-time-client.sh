#!/bin/bash
set -euo pipefail

if [[ $# != 3 ]]; then
    printf 'Usage: %s BUSYBOX_1_37_0_TAR ARM_CROSS_PREFIX NEW_OUTPUT_DIR\n' "$0" >&2
    exit 2
fi
archive=$(realpath "$1")
export CROSS_COMPILE
CROSS_COMPILE=$(realpath -m "$2")
output=$(realpath -m "$3")
printf '%s  %s\n' 3311dff32e746499f4df0d5df04d7eb396382d7e108bb9250e7b519b837043a4 "$archive" |
    sha256sum -c -
mkdir "$output"
tar xf "$archive" -C "$output"
cd "$output/busybox-1.37.0"
export SOURCE_DATE_EPOCH=1795910400
make ARCH=arm allnoconfig > "$output/config.log" 2>&1
sed -i 's/^CONFIG_SH_IS_ASH=y$/# CONFIG_SH_IS_ASH is not set/' .config
for feature in BUSYBOX STATIC NTPD SH_IS_NONE; do
    sed -i "s/^# CONFIG_$feature is not set$/CONFIG_$feature=y/" .config
done
make ARCH=arm oldconfig < /dev/null >> "$output/config.log" 2>&1
for feature in BUSYBOX STATIC NTPD SH_IS_NONE; do
    grep -Fxq "CONFIG_$feature=y" .config
done
for feature in FEATURE_NTPD_SERVER FEATURE_NTPD_CONF FEATURE_NTP_AUTH; do
    grep -Fxq "# CONFIG_$feature is not set" .config
done
make -j"${REVIVAL_JOBS:-4}" ARCH=arm > "$output/build.log" 2>&1
grep -Fxq '#define NUM_APPLETS 1' include/NUM_APPLETS.h
"${CROSS_COMPILE}strip" -o "$output/busybox" busybox
cp .config "$output/busybox.config"
(cd "$output" && sha256sum busybox busybox.config > SHA256SUMS)
