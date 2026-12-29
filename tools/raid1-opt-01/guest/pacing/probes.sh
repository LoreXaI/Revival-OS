#!/bin/bash
# New supplemental modules only on the private guest copy after building zImage.
set -euo pipefail
umask 077
lab=$(realpath "$1")
tmp=$(realpath "$2")
src=$(realpath "$(dirname "$0")")
root="$lab/lab-results/raid1-opt-01/c"
out="$root/pacing/probes"
test ! -e "$root/STOP"
test ! -e "$root/pacing/STOP"
mkdir "$out"
cd "$tmp/linux"
test "$(stat -c '%d:%i' drivers/md/raid1.c)" != "$(stat -c '%d:%i' "$root/build/linux-6.12.119/drivers/md/raid1.c")"
sha256sum -c "$tmp/kernel.sha256"
echo '2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00  drivers/md/raid1.c'|sha256sum -c
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
cp drivers/md/raid1.c "$tmp/ref.c"
restore() { cp "$tmp/ref.c" drivers/md/raid1.c; }
trap restore EXIT
for tag in REF C4; do
    restore
    if test "$tag" = C4; then
        echo "e3ad15f877465134ed764708e7eccc6f64200fa463c69e71abf1811c218ab5f8  $src/../../C4.patch"|sha256sum -c
        patch --fuzz=0 -p1 < "$src/../../C4.patch"
    fi
    python3 -B "$src/barrier.py" "$tmp/linux"
    make -s -j2 drivers/md/raid1.ko
    cp drivers/md/raid1.ko "$out/$tag.ko"
    "$CROSS_COMPILE"objcopy --dump-section ".note.gnu.build-id=$out/$tag.note" "$out/$tag.ko" "$tmp/extra.ko"
done
restore
trap - EXIT
(cd "$out";sha256sum *.note *.ko > pins)
