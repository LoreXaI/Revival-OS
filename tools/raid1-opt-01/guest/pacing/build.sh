#!/bin/bash
# New scratch directory only, with an independent, verified reference tree.
set -euo pipefail
umask 077
lab=$(realpath "$1")
tmp=$(realpath "$2")
src=$(realpath "$(dirname "$0")")
root="$lab/lab-results/raid1-opt-01/c"
tree="$tmp/linux"
test ! -e "$root/STOP"
test ! -e "$root/pacing/STOP"
if test ! -e "$tree"; then cp -a "$root/build/linux-6.12.119" "$tree"; fi
test "$(stat -c '%d:%i' "$tree/drivers/md/md.c")" != "$(stat -c '%d:%i' "$root/build/linux-6.12.119/drivers/md/md.c")"
cd "$tree"
sha256sum -c "$root/build/SHA256SUMS"
python3 -B "$src/control.py" "$tree" "$lab/worktrees/kirkwood-sim/tools/kirkwood-sim/sim08/release"
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s -j2 zImage
sha256sum .config drivers/md/md.c arch/arm/boot/zImage > "$tmp/kernel.sha256"
