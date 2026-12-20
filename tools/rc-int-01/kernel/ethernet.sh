#!/bin/bash
# Keep the original kit-selected p1 set. Rebuild and compare every in-tree module.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
work=$(realpath -e "$1")
dest=$(realpath -e "$2")
# For the r5-only build the kit reference is sufficient. No XOR pair is built.
if [[ $# == 3 && $3 == H3 ]]; then
    cmp "$work/historical/kernel/.config" "$XOR_REPO/tools/ethernet-consolidation/lcd.config"
    python3 "$repo/buildroot/full-system/kernel/check-raid-modules.py" --lcd-r4 \
        "$work/historical/kernel/modroot/lib/modules/${INCUMBENT##*/}" --image "$P1"
else
    test -f "$work/rc-pair.complete"
fi
source "$XOR_REPO/tools/ethernet-consolidation/env.sh"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$work"
ref=$work/historical/kernel
src=$work/eth-src
obj=$work/eth-build
cp -al "$work/historical/source" "$src"
mkdir "$obj"
cp "$ref/.config" "$obj/.config"
make -s -C "$src" O="$obj" olddefconfig
prior=stock
for profile in "${@:3}"; do
    case "$profile" in R0|H3|ETH-H|R1) ;; *) exit 2 ;; esac
    target=$dest/$profile
    mkdir "$target"
    echo "Building $profile"
    python3 "$here/../ethernet/apply.py" "$src" "$profile" --require "$prior" >"$target/driver.json"
    prior=$profile
    if [[ $profile = R0 ]]; then
        cmp "$src/drivers/net/ethernet/marvell/mv643xx_eth.c" "$work/src/drivers/net/ethernet/marvell/mv643xx_eth.c"
    fi
    # Same Kbuild-only add-ons as build-raid-modules.sh, never set in Kconfig.
    make -s -C "$src" O="$obj" -j"$JOBS" zImage modules \
        CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m \
        CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m \
        CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m
    cmp "$ref/.config" "$obj/.config"
    cmp "$ref/include/config/auto.conf" "$obj/include/config/auto.conf"
    cmp "$ref/include/generated/autoconf.h" "$obj/include/generated/autoconf.h"
    cmp "$ref/Module.symvers" "$obj/Module.symvers"
    moddir=lib/modules/${INCUMBENT##*/}
    make -s -C "$src" O="$obj" INSTALL_MOD_PATH="$work/compare-$profile" INSTALL_MOD_STRIP=1 modules_install
    diff -qr "$ref/rebuilt/$moddir/kernel" "$work/compare-$profile/$moddir/kernel"
    cp -a "$ref/modroot" "$target/"
    depmod -b "$target/modroot" -e -F "$obj/System.map" "${INCUMBENT##*/}" 2>"$work/depmod-$profile.log"
    test ! -s "$work/depmod-$profile.log"
    diff -qr "$ref/modroot" "$target/modroot"
    python3 "$repo/buildroot/full-system/kernel/check-raid-modules.py" --lcd-r4 \
        "$target/modroot/$moddir" --image "$P1"
    python3 "$here/bundle.py" "$profile" "$obj" "$target"
done
