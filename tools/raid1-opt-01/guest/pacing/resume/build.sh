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
case "${3:-resume}" in
    resume) pin="$tmp/kernel.sha256"; recipe=(inject.py); name=resume;;
    ramp) pin="$src/resume.sha256"; recipe=(ramp.py build); name=ramp;;
    target) pin="$src/ramp.sha256"; recipe=(target.py build); name=target;;
    *) exit 2;;
esac
for f in drivers/md/md.c kernel/sched/core.c block/bio.c; do
    test "$(stat -c '%d:%i' "$tree/$f")" != "$(stat -c '%d:%i' "$root/build/linux-6.12.119/$f")"
done
cd "$tree"
sha256sum -c "$pin"
python3 -B "$src/${recipe[0]}" "${recipe[@]:1}" "$tree"
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s -j2 zImage
sha256sum kernel/sched/core.c block/bio.c .config drivers/md/md.c arch/arm/boot/zImage > "$tmp/$name.sha256"
cmp "$src/$name.sha256" "$tmp/$name.sha256"
