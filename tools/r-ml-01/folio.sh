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
python3 -B "$src/pool.py" "$tmp/linux"
python3 -B "$src/folio.py" "$tmp/linux"
label=${4:-folio}
case "$label" in
    light)
        sed -i '/ac\[0\]++;/d; /ac\[1\] +=/d; s/ ac\[2\]++;//' drivers/md/pool-pages.inc
        ! grep -F 'ac[0]' drivers/md/pool-pages.inc || exit 1
        ;;
    folio) ;;
    *) exit 2 ;;
esac
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s -j2 drivers/md/raid1.ko
cp drivers/md/raid1.ko "$tmp/C4.ko"
"${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/C4.note" "$tmp/C4.ko" "$tmp/tmp.ko"
sha256sum drivers/md/pool-pages.inc kernel/sched/core.c block/bio.c .config drivers/md/md.c drivers/md/raid1.c arch/arm/boot/zImage > "$tmp/$label.sha256"
cd "$tmp"
sha256sum C4.{ko,note} >> $label.sha256
