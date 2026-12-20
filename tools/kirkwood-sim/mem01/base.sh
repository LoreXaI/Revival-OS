#!/bin/bash
set -euo pipefail
out=${1:?new absolute directory}
src=${2:?linux tree}
mkdir "$out"
ref=389ded37b221669903200be7f369efce8482325c
driver=drivers/net/ethernet/marvell/mv643xx_eth.c
dir=kernel/patches/6.12/ethernet/experiments
tools=docs/evidence/v1.91-rc1/tools/ethernet
for patch in c1-mv643xx-native-tx-credit c2-mv643xx-native-refill-credit t0-mv643xx-c2-poll-time; do
    git show "$ref:$dir/$patch.patch" > "$out/${patch%%-*}.patch"
done
for file in overlay verify_arm; do git show "$ref:$tools/c0/$file.py" > "$out/$file.py"; done
mkdir -p "$out/$(dirname "$driver")"
cp "$src/$driver" "$out/$driver"
cp "$src/drivers/net/ethernet/marvell/Kconfig" "$out/$(dirname "$driver")/"
cd "$out"
patch --batch --fuzz=0 -p1 < c1.patch
patch --batch --fuzz=0 -p1 < c2.patch
cp "$driver" c2.c
python3 -B overlay.py c2 c2.c c0.c
cp c0.c "$driver"
patch --batch --fuzz=0 -p1 < t0.patch
cp "$driver" t0.c
cp c2.c "$driver"
sha256sum -c <<'HASH'
7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d  c2.c
53f8dc298bc90f03d8c0438df4fcbed4a4ee242ee7c215b40ec565a09914c189  c0.c
1ea0a2e6038205049f20f0c94a60b6ce6f51312d8aba36b4d6f517139fa17544  t0.c
HASH
