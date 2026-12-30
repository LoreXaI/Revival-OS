#!/bin/bash
set -euo pipefail
tmp=$(realpath -e "$1")
lab=$R/out
here=$(cd "$(dirname "$0")" && pwd)
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
mkdir "$tmp/volume"
cp "$tmp/linux/mm/readahead.c" "$tmp/volume/before.c"
python3 -B "$here/volume.py" "$tmp/linux"
make -s -j4 -C "$tmp/linux" zImage
cp "$tmp/pick/"{raid1.ko,note} "$tmp/volume"
cp "$tmp/linux/arch/arm/boot/zImage" "$tmp/volume"
(cd "$tmp/volume"; sha256sum note raid1.ko zImage)
