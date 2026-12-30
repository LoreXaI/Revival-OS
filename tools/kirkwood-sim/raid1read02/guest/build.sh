#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(realpath -m "$1")
lab=$R/out
bash "$here/../../raid1read/guest/build.sh" "$tmp"
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
python3 -B "$here/install.py" "$tmp/linux" "${2-final}"
make -s -j4 -C "$tmp/linux" zImage
mkdir "$tmp/exp"
cp "$tmp/pick/"{raid1.ko,note} "$tmp/exp"
cp "$tmp/linux/arch/arm/boot/zImage" "$tmp/exp"
(cd "$tmp/exp"; sha256sum note raid1.ko zImage)
