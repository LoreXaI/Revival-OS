#!/bin/bash
set -euo pipefail
out=$(realpath -m "${1:?new output directory}")
export MEM_REPO
MEM_REPO=$(realpath "${2:?repo containing SATA history}")
cd "$(dirname "$0")"
mkdir "$out"
python3 -B replay.py "$MEM_REPO" "$out/ml03"
python3 -B -m unittest -v test_pressure
for seed in 201 202; do
  PYTHONHASHSEED="$seed" python3 -B pressure.py "$MEM_REPO" "$out/$seed"
  PYTHONHASHSEED="$seed" python3 -B falsify.py "$MEM_REPO" "$out/$seed"
done
for name in pressure.csv pressure.json extension.jsonl extension.json margins.json; do
  cmp "$out/201/$name" "$out/202/$name"
  if [[ -f "$name" ]]; then cmp "$out/201/$name" "$name"; fi
done
sha256sum "$out/201/"*
