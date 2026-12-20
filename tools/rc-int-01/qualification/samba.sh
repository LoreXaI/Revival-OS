#!/bin/bash
# Replay B's pinned ARM service fixture against rev2. Temporary extraction only.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
umask 077
lab=$(realpath "${1:?lab out/}")
out=$(realpath -m "${2:?fresh output}")
roots=$(realpath "${3:?p1 images}")
export HEADERS=$lab/r4-native-ccm/headers/usr/include
export CC=$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-gcc
export QEMU=$lab/legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-arm
export PATCHELF=$lab/lab-results/rc191-smb-s1/host/patchelf-0.13.20210805.a949ff2/src/patchelf
test "$(sha256sum "$PATCHELF" | cut -d' ' -f1)" = 11aaea069965f9a384f4d9c09ddf93fa99a9a3a634560a9e6efa726a60a75d7e
cd "$(dirname "$0")"/../../..
mkdir "$out"
pinned=c881c5917c340ec94b3b7ee0dcdef8bb3c8adb17
git diff --exit-code "$pinned" -- buildroot/full-system/{samba-s1,install-samba-cesa.py,smb-read-only.conf,revival-smb-read-only,discovery/revival-discovery}
git archive "$pinned" tools/smb-s1 | tar -x -C "$out"
ln -s "$PWD/buildroot" "$out/buildroot"
cd "$out"
test -n "$S0"
grep -Eq '^[0-9a-f]{64}$' <<<"$S0"
sed -i "s/48097b28ac2c99a0235a6b77abfc74c9e09e283bdfa04b58df4385eb1fbf0272/$S0/" tools/smb-s1/replay.sh
bash tools/smb-s1/replay.sh "$roots/S0.ext4" "$out/replay"
(cd replay && sha256sum --quiet -c results.sha256)
python3 -B tools/smb-s1/image.py replay "$roots/S1.ext4" "$S1" | tee image.log
sha256sum tools/smb-s1/* | sort -k 2 >scripts.sha256
