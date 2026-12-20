#!/bin/bash
# Laboratory pair only. O=, staging and guest module images are never shared.
set -euo pipefail
umask 077
export LC_ALL=C
lab=$(realpath "${1:?lab out/}")
out=$(realpath -m "${2:?new workdir}")
profile=${3:?OFF or ON}
case "$profile" in OFF) action=--disable;; ON) action=--enable;; *) exit 2;; esac
test ! -e "$out/$profile"
mkdir -p "$out"
test "$(df -Pk "$out" | awk 'END{print $4}')" -ge 5242880
mkdir "$out/$profile"
cd "$out/$profile"
src=$lab/r4-root-md/lcd-lab/source
base=$lab/r4-root-md/kernel/.config
export ARCH=arm CROSS_COMPILE=$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-
tools=$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr
export PATH="$tools/bin:$PATH" BISON_PKGDATADIR="$tools/share/bison" M4="$tools/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
kernel=$PWD/kernel
stage=$PWD/modroot
rel=6.12.119-arm926-xor-lab
mkdir "$kernel"
cp "$base" kernel/.config
grep -qx '# CONFIG_DMADEVICES is not set' "$base"
grep -qx 'CONFIG_OF=y' "$base"
"$src/scripts/config" --file kernel/.config --enable DMADEVICES "$action" ASYNC_TX_DMA
build=(make -s -C "$src" O="$kernel" LOCALVERSION=-arm926-xor-lab)
"${build[@]}" olddefconfig
"$src"/scripts/diffconfig "$base" kernel/.config >delta.txt
for k in DMADEVICES DMA_OF DMA_ENGINE MD BLK_DEV_MD MD_RAID1 ARCH_VERSATILE; do
    grep -qx "CONFIG_$k=y" kernel/.config
done
for k in MD_RAID0 MD_RAID10 MD_RAID456 ASYNC_CORE ASYNC_MEMCPY ASYNC_XOR ASYNC_PQ ASYNC_RAID6_RECOV; do
    grep -qx "CONFIG_$k=m" kernel/.config
done
if grep -E '^CONFIG_(DMA_ENGINE_RAID|ASYNC_TX_ENABLE_CHANNEL_SWITCH|MV_XOR|DMATEST|AMBA_PL08X)=' kernel/.config; then exit 1; fi
if test "$profile" = ON; then
    grep -qx CONFIG_ASYNC_TX_DMA=y kernel/.config
else
    grep -qx '# CONFIG_ASYNC_TX_DMA is not set' kernel/.config
fi
"${build[@]}" -j"${JOBS:-2}" zImage modules
grep -qx "$rel" kernel/include/config/kernel.release
"${CROSS_COMPILE}nm" -u kernel/crypto/async_tx/async_tx.ko |
    awk '{print $NF}' | sort >async-imports.txt
if test "$profile" = ON; then
    for symbol in dma_find_channel dmaengine_get dmaengine_put; do
        grep -qx "$symbol" async-imports.txt
    done
elif grep -Ex 'dma_find_channel|dmaengine_get|dmaengine_put' async-imports.txt; then
    exit 1
fi
for file in kernel/include/config/auto.conf kernel/include/generated/autoconf.h; do
    if test "$profile" = ON; then
        grep -Eq '^(#define CONFIG_ASYNC_TX_DMA 1|CONFIG_ASYNC_TX_DMA=y)$' "$file"
    elif grep -q CONFIG_ASYNC_TX_DMA "$file"; then
        exit 1
    fi
done
# Same eleven files as the modular ARM926 lab. Build dependency indices
# from this kernel exclusively. Mount as a separate read-only module tree.
m=$stage/lib/modules/$rel
mkdir -p "$m/kernel"
(
    cd kernel
    for p in drivers/md/{raid0,raid10,raid456}.ko crypto/xor.ko crypto/async_tx/{async_tx,async_memcpy,async_xor,async_pq,async_raid6_recov}.ko lib/{libcrc32c,raid6/raid6_pq}.ko; do
        cp --parents "$p" "$m/kernel/"
        printf 'kernel/%s\n' "$p"
    done > "$m/modules.order"
    cp modules.builtin modules.builtin.modinfo "$m/"
)
depmod -b "$stage" -e -F kernel/System.map "$rel" 2>depmod.log
if test -s depmod.log; then cat depmod.log >&2; exit 1; fi
(
    cd "$stage/lib/modules"
    find "$rel" -name '*.ko' -type f | sort | xargs sha256sum >modules.sha256
)
truncate -s 16M modules.ext4
mkfs.ext4 -q -F -d "$stage/lib/modules" modules.ext4
e2fsck -fn modules.ext4
sha256sum kernel/{.config,arch/arm/boot/zImage,Module.symvers,include/config/auto.conf,include/generated/autoconf.h} modroot/lib/modules/modules.sha256 modules.ext4 async-imports.txt >SHA256SUMS
(
    cd "$src"
    sha256sum drivers/md/{md,raid5}.c drivers/dma/{Kconfig,dmaengine.c} crypto/async_tx/*.c include/linux/dmaengine.h
) >source.sha256
sha256sum "$base" "${CROSS_COMPILE}gcc" | awk '{n=split($2,p,"/");print $1"  "p[n]}' >inputs.sha256
"${CROSS_COMPILE}gcc" --version | head -1
if test -s ../OFF/SHA256SUMS && test -s ../ON/SHA256SUMS; then
    cmp ../OFF/source.sha256 ../ON/source.sha256
    cmp ../OFF/inputs.sha256 ../ON/inputs.sha256
    sed '/CONFIG_ASYNC_TX_DMA/d' ../OFF/kernel/.config >../OFF/common
    sed '/CONFIG_ASYNC_TX_DMA/d' ../ON/kernel/.config >../ON/common
    cmp ../OFF/common ../ON/common
    "$src"/scripts/diffconfig ../OFF/kernel/.config ../ON/kernel/.config
fi
