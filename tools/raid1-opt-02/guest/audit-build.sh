#!/bin/bash
set -euo pipefail
umask 077
lab=$(realpath "$1")
tmp=$(realpath "$2")
here=$(realpath "$(dirname "$0")")
(cd "$tmp/kit" && sha256sum --quiet -c "$here/pins.sha256")
python3 -B "$here/audit.py" "$tmp"
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$here/build.sh")
cd "$tmp/linux"
make -s -j2 drivers/md/raid1.ko
cp drivers/md/raid1.ko "$tmp/kit/AUDIT.ko"
"${CROSS_COMPILE}objcopy" --dump-section ".note.gnu.build-id=$tmp/kit/AUDIT.note" "$tmp/kit/AUDIT.ko" "$tmp/temp.ko"
cd "$tmp/kit"
sha256sum AUDIT.ko AUDIT.note > ../audit-pins
