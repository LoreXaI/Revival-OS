#!/bin/bash
set -euo pipefail
out=${1:?new absolute path}
linux=${2:?linux}
src=${3:?source}
build=${4:?lcd}
mkdir "$out"
bash base.sh "$out/base" "$linux"
python3 -B layout.py "$out/base" "$build" > "$out/layout.json"
cmp "$out/layout.json" results/layout.json
python3 -B driver/verify.py "$out/base" > "$out/host.json"
cmp "$out/host.json" driver/host.json
python3 -B driver/truesize.py "$out/layout.json" > "$out/truesize.json"
cmp "$out/truesize.json" driver/truesize.json
cp -r "$out/base" "$out/pp"
python3 -B driver/render.py "$out/pp" R2 | patch -d "$out/pp" --batch --fuzz=0 -s -p1
bash arm-prep.sh "$out/build" "$src" "$build" "$out/pp/drivers/net/ethernet/marvell/Kconfig"
python3 -B arm.py "$out/base" "$out/build" "$build" "$out/objects"
python3 -B arm.py "$out/base" "$out/build" "$build" "$out/diagnostic" --mem
for part in objects diagnostic; do
    cmp "$out/$part/arm.tsv" "results/$part.tsv"
done
python3 -B bundle.py "$out/base" "$linux" "$out/objects" "$out/patches"
python3 -B inspect_arm.py "$out/objects" "$out/build/cross" "$build" "$out/patches/H-to-R1.patch" > "$out/calls.json"
cmp "$out/calls.json" results/calls.json
for p in "$out/patches/"*.patch; do cmp "$p" "patches/$(basename "$p")"; done
CC=cc python3 -B side/check.py "$out/base" "$linux" > "$out/pairs.json"
cmp "$out/pairs.json" side/pairs.json
python3 -B arm_side.py "$out/base" "$out/build" "$build" "$out/side"
for name in side.tsv R1B.json; do cmp "$out/side/$name" "results/$name"; done
for p in "$out/side/"*.patch; do cmp "$p" "patches/$(basename "$p")"; done
python3 -B assembly.py "$out/objects" "$out/side" "$build" "$out/build/cross" "$out"
cmp "$out/assembly.tsv" results/assembly.tsv
python3 -B -m frag.diff "$linux" > "$out/frag.json"
cmp "$out/frag.json" frag/diff.json
python3 -B paths.py "$out/objects" "$out/side" "$build" "$out/build/cross" "$out/paths.tsv"
cmp "$out/paths.tsv" results/paths.tsv
