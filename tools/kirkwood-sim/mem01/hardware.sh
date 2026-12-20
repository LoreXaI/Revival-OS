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
