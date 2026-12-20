#!/bin/bash
# Test helpers extracted directly from upstream and the candidate source tree.
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
lab=$(realpath "${1:?lab out/}")
src=$(realpath "${2:?patched source}")
out=$(realpath -m "${3:?new output}")
mkdir "$out"
cd "$(dirname "$0")"/../../..
export CROSS_COMPILE=$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-
export QEMU_ARM=$lab/legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-arm
up=$lab/md-612-depth4/linux-6.12.119
ref=$lab/md-191-lab/linux-6.18.68
for arch in arm926 x86_64; do
    for side in upstream candidate; do
        if test "$side" = upstream; then expected=16; input=$up; else expected=0; input=$src; fi
        python3 -B docs/evidence/v1.91-rc1/tools/check_md_clone_accounting.py --arch "$arch" \
            --expect-leaks "$expected" "$input" "$out/$arch-$side"
    done
done
python3 -B tools/rc-int-01/qualification/check_scope.py "$up" "$src" "$ref" "$out/scope" | tee "$out/scope.log"
for tree in "$up" "$src" "$ref"; do
    (cd "$tree"; sha256sum drivers/md/{md.c,md.h,raid5.c} block/genhd.c)
done > "$out/sources.sha256"
(cd "$out"; sha256sum */{cases.csv,summary.txt} scope/decisions.{arm,c} scope.log >SHA256SUMS)
