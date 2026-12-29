#!/bin/bash
set -euo pipefail
tmp=$PWD
lab=$R/out
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
mkdir -p "$1"
cd linux
make -s -j3 zImage
make -s -j3 drivers/md/raid1.ko
cp arch/arm/boot/zImage "$tmp/$1/native"
cp drivers/md/raid1.ko "$tmp/$1/U.ko"
"$CROSS_COMPILE"objcopy --dump-section ".note.gnu.build-id=$tmp/$1/U.note" "$tmp/$1/U.ko" "$tmp/temp.ko"
cd "$tmp/$1"
sha256sum native U.ko U.note > pins
cat pins
