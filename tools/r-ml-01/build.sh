#!/bin/bash
# New scratch directory only, with an independent, verified reference tree.
set -euo pipefail
umask 077
lab=$(realpath "$1")
tmp=$(realpath "$2")
src=$(realpath "$(dirname "$0")")
root="$lab/lab-results/raid1-opt-01/c"
tree="$tmp/linux"
test ! -e "$root/STOP"
test ! -e "$root/pacing/STOP"
pin="$src/../raid1-opt-01/guest/pacing/resume/idle/validate/write/filter.sha256"; recipe=(inject.py)
for f in drivers/md/raid1.c fs/iomap/direct-io.c drivers/md/md.c kernel/sched/core.c block/bio.c; do
    test "$(stat -c '%d:%i' "$tree/$f")" != "$(stat -c '%d:%i' "$root/build/linux-6.12.119/$f")"
done
cd "$tree"
grep -v zImage "$pin" |sha256sum -c -
python3 -B "$src/${recipe[0]}" "${recipe[@]:1}" "$tree"
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s -j2 zImage
cp drivers/md/raid1.c "$tmp/ref.ml"
for tag in REF C4; do
    cp "$tmp/ref.ml" drivers/md/raid1.c
    if test "$tag" = C4; then patch --fuzz=0 -p1 < "$src/../raid1-opt-01/C4.patch";fi
    python3 -B "$src/barrier.py" "$tree"
    make -s -j2 drivers/md/raid1.ko
    cp drivers/md/raid1.ko "$tmp/$tag.ko"
    "${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/$tag.note" "$tmp/$tag.ko" "$tmp/tmp.ko"
done
sha256sum kernel/sched/core.c block/bio.c .config drivers/md/md.c drivers/md/raid1.c arch/arm/boot/zImage > "$tmp/ml.sha256"
cd "$tmp"
sha256sum {C4,REF}.{ko,note} >> ml.sha256
