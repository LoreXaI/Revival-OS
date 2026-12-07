#!/bin/bash
set -euo pipefail
[[ $# = 3 ]] || { echo 'Usage: build-telnet-busybox.sh BUSYBOX_ARCHIVE CROSS_PREFIX NEW_OUTPUT' >&2; exit 2; }
archive=$(realpath "$1")
export CROSS_COMPILE=$(realpath -m "$2")
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-1735689600}
output=$(realpath -m "$3")
printf '%s  %s\n' 3311dff32e746499f4df0d5df04d7eb396382d7e108bb9250e7b519b837043a4 "$archive" | sha256sum -c -
mkdir "$output"
tar xf "$archive" -C "$output"
source_dir="$output/busybox-1.37.0"
(
    cd "$source_dir"
    make ARCH=arm allnoconfig
    # Keep the multicall dispatcher and usage output for the two applets.
    sed -i -e 's/^# CONFIG_TELNETD is not set$/CONFIG_TELNETD=y/' \
        -e 's/^# CONFIG_BUSYBOX is not set$/CONFIG_BUSYBOX=y/' \
        -e 's/^# CONFIG_SHOW_USAGE is not set$/CONFIG_SHOW_USAGE=y/' \
        -e 's/^# CONFIG_TCPSVD is not set$/CONFIG_TCPSVD=y/' \
        -e 's/^CONFIG_SH_IS_ASH=y$/# CONFIG_SH_IS_ASH is not set/' \
        -e 's/^# CONFIG_SH_IS_NONE is not set$/CONFIG_SH_IS_NONE=y/' .config
    set +o pipefail
    yes '' | make ARCH=arm oldconfig
    set -o pipefail
    for feature in BUSYBOX SHOW_USAGE TELNETD TCPSVD SH_IS_NONE; do grep -Fx "CONFIG_$feature=y" .config; done
    make -j"${REVIVAL_JOBS:-4}" ARCH=arm busybox
    "${CROSS_COMPILE}strip" busybox
    cp busybox .config "$output"
)
(cd "$output" && sha256sum busybox .config > SHA256SUMS)
