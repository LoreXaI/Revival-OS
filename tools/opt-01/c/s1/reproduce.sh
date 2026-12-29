#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Rebuild from a local experimental image and target headers, no mount/network.
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_S1_TRACE ABI_FIXTURE
R=$(realpath -e "$1")
IMAGE=$(realpath -e "$2")
P=$(cd "$(dirname "$0")" && pwd)
[[ "$3" = /* ]]
umask 077
mkdir "$3"
cd "$3"
echo "2e6dee83c928385d2c5b20ad8fc68f05c1939c34c97551b95ae28e7bae9a7719  $IMAGE" | sha256sum -c -
mkdir -p root/usr
for lib in /lib /usr/lib; do
 debugfs -R "rdump $lib $PWD/root$(dirname "$lib")" "$IMAGE" >> root.log 2>&1
done
echo '7e680214b3b5cce273c1314e0d0f0ef6524791a2b12a40b7f29d85b5be0244b3  root/usr/lib/revival/samba-s1/tx.so' | sha256sum -c -
cp "$P"/{variants.py,tx49.c,probe.c,abi.S,fast.S} .
bash "$P/run.sh" "$R" >run.log
bash "$P/cost.sh" "$R" >cost.log
bash "$P/tx49.sh" "$R" >tx49.log
python3 -B "$P/collect.py" > dataset.json
python3 -B "$P/replay.py" "$PWD/dataset.json"
