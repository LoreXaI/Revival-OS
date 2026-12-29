#!/bin/bash
set -euo pipefail
umask 077
here=$(realpath "$(dirname "$0")")
lab=$(realpath "$1")
src=$(realpath "$2")
tmp=$(realpath "$3")
test ! -e "$tmp/linux"
test ! -e "$lab/lab-results/raid1-opt-01/c/STOP"
test ! -e "$lab/lab-results/raid1-opt-01/c/pacing/STOP"
cp -a "$src"/{linux,LDMIA.ko,LDMIA.note,C4.ko,C4.note} "$tmp/"
cd "$tmp/linux"
sed -n '1,5p' "$here/../r-ml-01/light.sha256" |sha256sum --quiet -c -
head -2 "$here/transfer.sha256" |sha256sum --quiet -c -
sed -i 's/g->goal = 8 \* rate/g->goal = 2 * rate/;s/g->cap = 12 \* rate/g->cap = 3 * rate/' drivers/md/md.c
variant=small
if test "${4:-small}" = headroom;then
    sed -i 's/g->cap = 3 \* rate/g->cap = 5 * rate/' drivers/md/md.c
    variant=headroom
fi
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s -j2 zImage
sha256sum drivers/md/md.c arch/arm/boot/zImage > "$tmp/$variant.sha256"
