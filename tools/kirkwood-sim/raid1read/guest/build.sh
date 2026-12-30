#!/bin/bash
# New scratch only. H3 is always built separately, with no observers.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
lab=$(realpath -e "$R/out")
tmp=$(realpath -m "$1")
ref=$lab/lab-results/raid1-opt-01/c/build
mkdir "$tmp"
(cd "$ref/linux-6.12.119"; sha256sum --quiet -c ../SHA256SUMS)
test "$(sha256sum "$G/build.sh"|cut -d' ' -f1)" = 7e3dc148788865b3bd20cfc1883605d26ed9cdba372720f2554f7365429a6e24
cp -a "$ref/linux-6.12.119" "$tmp/linux"
cd "$tmp/linux"
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
cp "$lab/lab-results/raid1-opt-02/c/U.c" drivers/md/raid1.c
echo 'ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615  drivers/md/raid1.c'|sha256sum -c -
patch -p1 --fuzz=0 < "$here/../md/RR-LBA.patch"
mkdir "$tmp/clean"
make -s -j3 drivers/md/raid1.ko
cp drivers/md/raid1.ko arch/arm/boot/zImage "$tmp/clean/"
"${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/clean/note" "$tmp/clean/raid1.ko" "$tmp/temp.ko"
cmp "$tmp/clean/zImage" "$lab/lab-results/raid1-opt-02/c/kit/native"
python3 -B "$here/watch.py" .
for variant in src pick; do
    mkdir "$tmp/$variant"
    if test "$variant" = pick; then python3 -B "$here/pick.py" .; fi
    make -s -j4 zImage drivers/md/raid1.ko
    cp drivers/md/raid1.ko arch/arm/boot/zImage "$tmp/$variant/"
    "${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/$variant/note" "$tmp/$variant/raid1.ko" "$tmp/temp.ko"
    (cd "$tmp/$variant"; sha256sum note raid1.ko zImage)
done
