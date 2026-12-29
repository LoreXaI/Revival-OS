#!/bin/bash
# New scratch only. Never rebuild inside a frozen guest.
set -euo pipefail
umask 077
lab=$(realpath "$1")
tmp=$(realpath "$2")
patches=$(realpath "$3")
here=$(realpath "$(dirname "$0")")
old="$here/../../raid1-opt-01"
ref="$lab/lab-results/raid1-opt-01/c/build"
test ! -e "$tmp/linux"
(cd "$ref/linux-6.12.119"; sha256sum --quiet -c ../SHA256SUMS)
(cd "$patches"; sha256sum -c "$here/sources.sha256")
mkdir "$tmp/kit"
cp -a "$ref/linux-6.12.119" "$tmp/linux"
cd "$tmp/linux"
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
grep -qx CONFIG_MD_RAID1=m .config
grep -qx CONFIG_CPU_32v5=y .config
sha256sum --quiet -c - <<'HASH'
a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1  drivers/md/md.c
2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00  drivers/md/raid1.c
124afb7a79075f7d2e7591b308c956a0bde3a5638bf9ab8f500967be4b8493a9  .config
c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e  arch/arm/boot/zImage
HASH
cp arch/arm/boot/zImage "$tmp/kit/native"
cp "$lab"/lab-results/raid1-opt-01/c/modules/{C4,LDMIA,REF}.{ko,note} "$tmp/kit/"
(cd "$tmp/kit";grep -E '  (C4|LDMIA|REF)\.' "$old/guest/modules.sha256"|sha256sum --quiet -c -)
patch --fuzz=0 -p1 < "$patches/R.patch"
make -s -j2 zImage
cp arch/arm/boot/zImage "$tmp/kit/R"
"${CROSS_COMPILE}objdump" -dr drivers/md/md.o > "$tmp/md.S"
grep -E 'R_ARM_(CALL|JUMP24).*\byield$' "$tmp/md.S"
for tag in LDMIA C4; do
    cp "$ref/linux-6.12.119/drivers/md/raid1.c" drivers/md/raid1.c
    patch --fuzz=0 -p1 < "$old/$tag.patch"
    make -s -j2 drivers/md/raid1.ko
    cmp drivers/md/raid1.ko "$tmp/kit/$tag.ko"
    if test "$tag" = LDMIA; then
        patch --fuzz=0 -p1 < "$patches/U.patch"
        make -s -j2 drivers/md/raid1.ko
        cp drivers/md/raid1.ko "$tmp/kit/U.ko"
        "${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/kit/U.note" "$tmp/kit/U.ko" "$tmp/temp.ko"
        "${CROSS_COMPILE}objdump" -dr "$tmp/kit/U.ko" > "$tmp/U.S"
        for sym in mempool_resize mempool_alloc_preallocated mempool_alloc_noprof; do grep -E "R_ARM_CALL.*\b$sym$" "$tmp/U.S"; done
        grep -q cmpeq "$tmp/U.S"
        cp drivers/md/raid1.c "$tmp/U.c"
    fi
done
cd "$tmp/kit"
sha256sum native R *.ko *.note > ../pins
cat ../pins
