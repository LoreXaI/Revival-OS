#!/bin/bash
set -euo pipefail
umask 077
lab=$(realpath "$1")
tmp=$(realpath "$2")
src=$(realpath "$(dirname "$0")")
root="$lab/lab-results/raid1-opt-01/c"
ml="$src/../../r-ml-01"
opt="$src/../../raid1-opt-01"
test ! -e "$root/STOP" && test ! -e "$root/pacing/STOP" || exit 1
[[ $tmp = /tmp/* && -d $tmp/linux && ! -e $tmp/native.c ]]
cd "$tmp/linux"
test "$(stat -c '%d:%i' drivers/md/raid1.c)" != "$(stat -c '%d:%i' "$(cat "$root/pacing/idle/work")/linux/drivers/md/raid1.c")"
head -6 "$ml/ml.sha256" |sha256sum --quiet -c -
grep -qx 'CONFIG_CPU_32v5=y' .config
! grep -qx 'CONFIG_THUMB2_KERNEL=y' .config || exit 1
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
patch -R -F0 -p1 < "$opt/C4.patch"
cp drivers/md/raid1.c "$tmp/native.c"
for tag in C4 LDMIA REF; do
    cp "$tmp/native.c" drivers/md/raid1.c
    if test "$tag" != REF; then patch -F0 -p1 < "$opt/$tag.patch";fi
    if test "$tag" = C4; then grep raid1.c "$ml/ml.sha256" |sha256sum --quiet -c -;fi
    python3 -B "$ml/pool.py" "$tmp/linux"
    if test "$tag" = C4; then grep raid1.c "$ml/pool.sha256" |sha256sum --quiet -c -;fi
    python3 -B "$src/instrument.py" "$tmp/linux"
    make -s -j2 drivers/md/raid1.ko
    cp drivers/md/raid1.c "$tmp/$tag.c"
    cp drivers/md/raid1.ko "$tmp/$tag.ko"
    "$CROSS_COMPILE"objcopy --dump-section ".note.gnu.build-id=$tmp/$tag.note" "$tmp/$tag.ko" "$tmp/tmp.ko"
    "$CROSS_COMPILE"objdump -d "$tmp/$tag.ko" > "$tmp/$tag.asm"
done
cp drivers/md/pool-pages.inc "$tmp/"
sha256sum arch/arm/boot/zImage > "$tmp/pins"
cd "$tmp"
sha256sum pool-pages.inc {C4,LDMIA,REF}.{c,ko,note} >> pins
