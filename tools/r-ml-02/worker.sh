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
cp -a "$src"/{linux,LDMIA.ko,LDMIA.note} "$tmp/"
cd "$tmp/linux"
sed -n '1,5p' "$here/../r-ml-01/light.sha256" |sha256sum --quiet -c -
head -2 "$here/transfer.sha256" |sha256sum --quiet -c -
case "${4:-worker}" in
    worker|dispatch|queueprobe) variant=${4:-worker} ;;
    *) exit 2 ;;
esac
script=workers
if test "$variant" != worker;then script=$variant;fi
python3 -B "$here/$script.py"
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s -j2 zImage
sha256sum drivers/md/md.c arch/arm/boot/zImage > "$tmp/$variant.sha256"
for tag in LDMIA C4; do
    if test "$tag" = C4;then
        patch -R -F0 -p1 < "$here/../raid1-opt-01/LDMIA.patch"
        patch -F0 -p1 < "$here/../raid1-opt-01/C4.patch"
    fi
    make -s -j2 drivers/md/raid1.ko
    cp drivers/md/raid1.ko "$tmp/$tag.ko"
    "${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/$tag.note" "$tmp/$tag.ko" "$tmp/tmp.ko"
    (cd "$tmp";sha256sum "$tag.ko" "$tag.note") >> "$tmp/$variant.sha256"
done
