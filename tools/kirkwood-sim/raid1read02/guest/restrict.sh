#!/bin/bash
set -euo pipefail
tmp=$(realpath -e "$1")
lab=$R/out
here=$(cd "$(dirname "$0")" && pwd)
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
mkdir "$tmp/restrict"
cp "$tmp/linux/mm/readahead.c" "$tmp/restrict/before.c"
python3 -B "$here/restrict.py" "$tmp/linux"
make -s -j4 -C "$tmp/linux" zImage
cp "$tmp/pick/"{raid1.ko,note} "$tmp/restrict"
cp "$tmp/linux/arch/arm/boot/zImage" "$tmp/restrict"
(cd "$tmp/restrict"; sha256sum note raid1.ko zImage)
