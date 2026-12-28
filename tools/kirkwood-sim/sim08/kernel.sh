#!/bin/bash
# New, private r4 working tree only. Restore as in MEM-04 before using.
set -eu
dir=$(dirname "$(realpath "$0")")
root=$(realpath "$1")
tmp=$(realpath "$2")
abi=$(realpath "$3")
dest=$(realpath "$4")
cd "$tmp/linux"
test -e "$tmp/build/.config"
test ! -e include/linux/phy01.h
for profile in native short fine smooth tight; do test ! -e "$dest/$profile.img"; done
echo "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819  $tmp/build/arch/arm/boot/zImage" | sha256sum -c -
(cd "$abi"; sha256sum -c "$dir/abi.sha256")
patch -p1 --fuzz=0 < "$dir/s5-md.patch"
cp "$abi/phy01.h" include/linux/
cp "$abi/phy01.c" drivers/md/
echo 'obj-y += phy01.o' >> drivers/md/Makefile
. "$root/out/r4-root-md/env"
export TMPDIR="$tmp"
cp drivers/md/md.c "$tmp/md.s5"
for profile in native short fine smooth tight; do
    python3 "$dir/variant.py" "$profile" "$tmp/md.s5" > drivers/md/md.c
    make O="$tmp/build" LOCALVERSION=-arm926-md-lab -j6 zImage
    cp "$tmp/build/arch/arm/boot/zImage" "$dest/$profile.img"
    sha256sum "$dest/$profile.img"
done
(cd "$dest"; sha256sum -c "$dir/images.sha256")
