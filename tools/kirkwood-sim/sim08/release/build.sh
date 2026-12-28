#!/bin/bash
# New, private r4 working tree only. Restore as in MEM-04 before using.
set -eu
dir=$(dirname "$(realpath "$0")")
root=$(realpath "$1")
tmp=$(realpath "$2")
abi="$dir/../abi"
dest=$(realpath "$3")
cd "$tmp/linux"
test -e "$tmp/build/.config"
test ! -e include/linux/phy01.h
for profile in original carry sectors deadline smooth gate; do test ! -e "$dest/$profile.img"; done
echo "2c0e1ba396acbaff5b01d05bbde7bfcb185c194026034667d1f4860631116819  $tmp/build/arch/arm/boot/zImage" | sha256sum -c -
(cd "$abi"; sha256sum -c "$dir/../abi.sha256")
patch -p1 --fuzz=0 < "$dir/../s5-md.patch"
cp "$abi/phy01.h" include/linux/
cp "$abi/phy01.c" drivers/md/
echo 'obj-y += phy01.o' >> drivers/md/Makefile
. "$root/out/r4-root-md/env"
export TMPDIR="$tmp"
cp drivers/md/md.c "$tmp/md.s5"
cp drivers/md/raid1.c "$tmp/raid1.stock"
for profile in original carry sectors deadline smooth gate; do
    # For each functional matrix, also build matching modules before changing profile.
    PYTHONPATH="$dir/../.." python3 -B -m sim08.release.instrument "$tmp" "$profile"
    make O="$tmp/build" LOCALVERSION=-arm926-md-lab -j6 zImage
    cp "$tmp/build/arch/arm/boot/zImage" "$dest/$profile.img"
    if [ -n "${MATRIX_ROOT:-}" ] && [ "$profile" != smooth ] && [ "$profile" != original ]; then
        make O="$tmp/build" LOCALVERSION=-arm926-md-lab -j6 modules
        mkdir "$MATRIX_ROOT/$profile"
        ( cd "$root"; PYTHONPATH=out/md-191-bench-plan out/smb-191-server/env/bin/python -B "$dir/matrix.py" "$tmp/build" "$MATRIX_ROOT/$profile/matrix" --profile "$profile"
          python3 -B out/md-191-bench-plan/summarize.py "$MATRIX_ROOT/$profile/matrix" --release 6.12.119-arm926-md-lab )
    fi
    sha256sum "$dest/$profile.img"
done
(cd "$dest"; sha256sum -c "$dir/images.sha256")
make O="$tmp/build" LOCALVERSION=-arm926-md-lab -j6 modules
