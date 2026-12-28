#!/bin/bash
# Optional observer built only after the REF kernel is restored.
set -euo pipefail
g=$(realpath "$(dirname "$0")")
lab=$(realpath "$1")
dest=$(realpath "$2")
out=$(realpath "$3")
cd "$dest/linux-6.12.119"
sha256sum -c ../SHA256SUMS
test ! -e drivers/md/rc01.h
test ! -e "$out/DIAG.ko"
cp "$g/../diag/DIAG-REF.patch" "$g/../diag/rc01.h" "$out/"
(cd "$out";sha256sum -c - <<'HASH'
23517657662b52f28878ddd459a8886bfe9556d694f2e766ad68c44dfada2a54  DIAG-REF.patch
47a957a012bbafdefc351a1aeee12a9e90f68bd4d9f9b292845a12cef10711b7  rc01.h
HASH
)
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
cmp drivers/md/raid1.c "$out/ref.c"
restore() { cp "$out/ref.c" drivers/md/raid1.c; rm -f drivers/md/rc01.h; }
trap restore EXIT
cp "$out/rc01.h" drivers/md/
patch --fuzz=0 -p1 < "$out/DIAG-REF.patch"
make -s -j2 drivers/md/raid1.ko
cp drivers/md/raid1.ko "$out/DIAG.ko"
"${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$out/DIAG.note" "$out/DIAG.ko" "$out/tmp.ko"
restore
trap - EXIT
make -s -j2 drivers/md/raid1.ko
cmp "$out/REF.ko" drivers/md/raid1.ko
(cd "$out";sha256sum DIAG.ko DIAG.note)
