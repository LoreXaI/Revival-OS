#!/bin/bash
set -euo pipefail
umask 077
lab=$(realpath "$1")
base=$(realpath "$2")
tmp=$(realpath "$3")
src=$(realpath "$(dirname "$0")")
root="$lab/lab-results/raid1-opt-01/c"
test ! -e "$root/STOP"
test ! -e "$root/pacing/STOP"
test ! -e "$tmp/linux"
cp -a "$base/linux" "$tmp/linux"
cd "$tmp/linux"
head -6 "$src/ml.sha256" |sha256sum --quiet -c -
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
cd drivers/md
echo '8dc5d835ab007bc2d36ca02206a3e371b4b8693af88ec2f5c39656591dfe7b0c  raid1-10.c'|sha256sum -c -
sha256sum raid10.c raid1-10.c > "$tmp/shared"
cp raid1.c "$tmp/base.c"
sed -i 's/depth08 == 4 || depth08 == 8/depth08 == 4 || depth08 == 8 || depth08 == 16/' md.c
cd ../..
make -s -j2 zImage
sha256sum drivers/md/md.c arch/arm/boot/zImage > "$tmp/blocks.sha256"
for spec in 64-32 128-16 256-8 128-32 256-32;do
    size=${spec%-*}
    depth=${spec#*-}
    sed "s/(64\\*1024)/($size*1024)/" drivers/md/raid1-10.c > drivers/md/rml-pages.inc
    sed -e 's/"raid1-10.c"/"rml-pages.inc"/' -e "s/RESYNC_DEPTH 32/RESYNC_DEPTH $depth/g" "$tmp/base.c" > drivers/md/raid1.c
    make -s -j2 KCFLAGS=-fstack-usage drivers/md/raid1.ko
    cp drivers/md/raid1.ko "$tmp/$spec.ko"
    cp drivers/md/raid1.su "$tmp/$spec.su"
    "${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/$spec.note" "$tmp/$spec.ko" "$tmp/tmp.ko"
    (cd "$tmp";sha256sum "$spec".{ko,note} >> blocks.sha256)
done
(cd drivers/md && sha256sum -c "$tmp/shared")
