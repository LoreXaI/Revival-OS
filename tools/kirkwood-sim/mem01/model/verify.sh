#!/bin/bash
set -euo pipefail
out=$(realpath -m "${1:?new output directory}")
mkdir -p "$out"
cd "$(dirname "$0")/.."
python3 -B -m unittest -v model.test_model
for seed in 201 202; do
    PYTHONHASHSEED=$seed python3 -B -m model.differential > "$out/check.$seed.json"
    PYTHONHASHSEED=$seed python3 -B -m model.falsify > "$out/discontinuity.$seed.json"
    PYTHONHASHSEED=$seed python3 -B -m model.pinning > "$out/pinning.$seed.json"
done
for file in check discontinuity pinning; do
    cmp "$out/$file.201.json" "$out/$file.202.json"
    if test -f "model/$file.json"; then
        cmp "model/$file.json" "$out/$file.201.json"
    fi
    sha256sum "$out/$file.201.json"
done
