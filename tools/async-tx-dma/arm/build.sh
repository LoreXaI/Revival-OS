#!/bin/bash
# Laboratory only. No access to the board or download steps.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
eth=$repo/tools/ethernet-consolidation
work=$(realpath -m "$1")
[[ "$work" = /* && ! "$work" =~ [[:space:]] && "$work" != / ]]
phase=${2:-all}
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1
: "${CROSS_COMPILE:?absolute Bootlin prefix including trailing -}"
: "${LINUX_ARCHIVE:?linux-6.12.119.tar.xz}" "${LCD_NET:?LCD Net linux.config}"
: "${INCUMBENT:?incumbent LCD Lab directory}" "${P1:?r4 p1 file (read-only)}"
: "${BUSYBOX:?static BusyBox ARMv5TE}"
source "$eth/env.sh"
export REVIVAL_JOBS=$JOBS
release=6.12.119-lcd-lab-revival-direct-services
src=$work/src
ref=$work/historical
driver=drivers/net/ethernet/marvell/mv643xx_eth.c
dtb=marvell/kirkwood-ts419-6282.dtb
checker=$repo/buildroot/full-system/kernel/check-raid-modules.py
[[ $CROSS_COMPILE = /*/arm-linux- && $JOBS =~ ^[1-9][0-9]*$ && $INCUMBENT = */"$release" ]]
check_space() {
    local where=$work
    while [[ ! -d $where ]]; do where=$(dirname "$where"); done
    [[ $(df -B1 --output=avail "$where" | tail -1) -gt $(( (4+$1)*1024**3 )) ]] ||
        { echo "Insufficient space to preserve 4 GiB" >&2; exit 1; }
}
milestone() {
    [[ $phase = all || $phase = "$1" ]] || return 0
    printf '%s\n' "Starting $1"
    if [[ $1 = REF ]]; then
        check_space 3
        mkdir "$work"
        python3 "$here/audit.py" "$work" inputs
    else
        test -f "$work/$2.complete"
        test ! -e "$work/$1.complete"
        check_space 1
        python3 "$here/audit.py" "$work" verify-inputs
    fi
    "$1"
    touch "$work/$1.complete"
}
REF() {
    # The official recipe must verify the archive, LCD Net config, incumbent
    # ABI and zImage. Its kbuild-only parameters are never reused in the pair.
    bash "$repo/kit/build-kernel.sh" --raid-modules "$LINUX_ARCHIVE" \
        "$(dirname "$CROSS_COMPILE")" "$LCD_NET" "$INCUMBENT" "$ref"
    cmp "$ref/kernel/.config" "$eth/lcd.config"
    python3 "$checker" --lcd-r4 "$ref/kernel/modroot/lib/modules/$release" --image "$P1"
}
pair() {
    # Private hardlinked mirror. Break the sole source link affected by C2.
    cp -al "$ref/source" "$src"
    unlink "$src/$driver"
    cp "$ref/source/$driver" "$src/$driver"
    for patch in C1 C2; do
        patch -F0 -p1 --batch --forward -d "$src" < "$eth/patches/$patch.patch"
    done
    python3 "$here/audit.py" "$work" driver
    mkdir "$work/md"
    cp "$eth/lcd.config" "$work/md/.config"
    "$src/scripts/config" --file "$work/md/.config" -m BLK_DEV_MD -m MD_RAID0 \
        -m MD_RAID1 -m MD_RAID10 -m MD_RAID456
    make -s -C "$src" O="$work/md" olddefconfig
    "$src/scripts/diffconfig" "$eth/lcd.config" "$work/md/.config" >"$work/md.diff"
    for side in OFF ON; do
        cfg=$work/$side/.config
        mkdir "$work/$side"
        cp "$work/md/.config" "$cfg"
        flag=--disable
        if [[ $side = ON ]]; then flag=--enable; fi
        "$src/scripts/config" --file "$cfg" "$flag" ASYNC_TX_DMA
        make -s -C "$src" O="$work/$side" olddefconfig
        cp "$cfg" "$cfg.requested"
    done
    grep -Fx '# CONFIG_ASYNC_TX_DMA is not set' "$work/OFF/.config"
    grep -Fx 'CONFIG_ASYNC_TX_DMA=y' "$work/ON/.config"
    "$src/scripts/diffconfig" "$work/OFF/.config" "$work/ON/.config" >"$work/option.diff"
    python3 "$here/audit.py" "$work" configs
}
side() {
    local which=$1 out=$work/$1 stage=$work/stage-$1
    local tree=$stage/lib/modules/$release
    local k=(make -s -j"$JOBS" -C "$src" O="$out")
    "${k[@]}" zImage modules "$dtb"
    "${k[@]}" crypto/async_tx/{async_tx,async_memcpy,async_xor,async_pq,async_raid6_recov}.i \
        drivers/md/raid5.i drivers/dma/{dmaengine,mv_xor}.i
    cmp "$out/.config.requested" "$out/.config"
    grep -Fx "$release" "$out/include/config/kernel.release"
    python3 "$here/audit.py" "$work" "$which"
    mkdir "$stage"
    "${k[@]}" INSTALL_MOD_STRIP=1 INSTALL_MOD_PATH="$stage" modules_install
    if [[ -L $tree/build ]]; then unlink "$tree/build"; fi

    # LCD Lab deliberately leaves CONFIG_CRYPTO_USER_API_SKCIPHER unset.
    # Build the same out-of-tree transport from this kernel for B's manifest.
    local ext=$work/ext-$which
    mkdir "$ext"
    cp "$src/crypto/algif_skcipher.c" "$ext/"
    printf 'obj-m := algif_skcipher.o\n' >"$ext/Kbuild"
    "${k[@]}" M="$ext" modules
    mkdir -p "$tree/extra/revival"
    "${CROSS_COMPILE}strip" --strip-debug -o "$tree/extra/revival/algif_skcipher.ko" \
        "$ext/algif_skcipher.ko"
    depmod -b "$stage" -e -F "$out/System.map" "$release" 2>"$out/depmod.log"
    if [[ -s $out/depmod.log ]]; then cat "$out/depmod.log" >&2; exit 1; fi
    python3 "$checker" "$tree"
    test -z "$(find "$tree" ! -type d ! -type f -print -quit)"
    python3 "$repo/buildroot/full-system/direct-rootfs1/pack.py" \
        --gen-init-cpio "$work/gen_init_cpio" --busybox "$BUSYBOX" \
        --module-tree "$tree" --output "$out/rescue"
}
OFF() {
    gcc -O2 -o "$work/gen_init_cpio" "$src/usr/gen_init_cpio.c"
    side OFF
}
ON() { side ON; }
transport() {
    bash "$here/transport.sh" "$work"
    bash "$here/identity.sh" "$work"
}
review() {
    python3 "$here/audit.py" "$work" review
}
case "$phase" in all|REF|pair|OFF|ON|transport|review) ;; *) exit 2 ;; esac
milestone REF
milestone pair REF
milestone OFF pair
milestone ON OFF
milestone transport ON
milestone review transport
