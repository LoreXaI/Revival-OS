#!/bin/bash
# Replay B's pinned ARM service fixture against r5. Temporary extraction only.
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
pinned=361aa1a7d8aca18b767a47caa646a25a27cf9046
git diff --exit-code "$pinned" -- buildroot/full-system/{samba-s1/install.py,samba-s1/tx.c,install-samba-cesa.py,smb-read-only.conf,discovery/revival-discovery}
git diff --exit-code f55fe48 -- buildroot/full-system/revival-smb-read-only
python3 -B buildroot/full-system/samba-s1/test-manifest.py
git archive "$pinned" tools/smb-s1 | tar -x -C "$out"
ln -s "$PWD/buildroot" "$out/buildroot"
cd "$out"
test -n "$S0"
grep -Eq '^[0-9a-f]{64}$' <<<"$S0"
test "$(sha256sum <"$roots/S0.ext4" | cut -d" " -f1)" = "$S0"
bash tools/smb-s1/replay.sh "$roots/S0.ext4" "$out/replay"
(cd replay && sha256sum --quiet -c results.sha256)
python3 -B tools/smb-s1/image.py replay "$roots/S1.ext4" "$S1" | tee image.log
sha256sum tools/smb-s1/* | sort -k 2 >scripts.sha256
