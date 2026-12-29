#!/bin/bash
set -euo pipefail
umask 077
here=$(realpath "$(dirname "$0")")
prev=$here/../r-ml-01
lab=$(realpath "$1")
tmp=$(realpath "$3")
bash "$prev/folio.sh" "$lab" "$2" "$tmp" light
cmp "$prev/light.sha256" "$tmp/light.sha256"
cd "$tmp/linux"
patch -R -F0 -p1 < "$here/../raid1-opt-01/C4.patch"
patch -F0 -p1 < "$here/../raid1-opt-01/LDMIA.patch"
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s -j2 drivers/md/raid1.ko
cp drivers/md/raid1.ko "$tmp/LDMIA.ko"
"${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/LDMIA.note" "$tmp/LDMIA.ko" "$tmp/tmp.ko"
sha256sum drivers/md/raid1.c arch/arm/boot/zImage > "$tmp/transfer.sha256"
cd "$tmp"
for tag in C4 LDMIA;do
    "${CROSS_COMPILE}objdump" -d --disassemble=raid1_different "$tag.ko" > "$tag.asm"
    grep -q '<raid1_different>:' "$tag.asm"
done
grep -q 'ldm' LDMIA.asm
sha256sum {C4,LDMIA}.{ko,note,asm} >> transfer.sha256
