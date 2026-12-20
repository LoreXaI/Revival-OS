#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
out=${1:?directory di output nuova}
mkdir "$out"
python3 -B -m unittest -v
PYTHONHASHSEED=102 python3 -B study.py "$out/cases.jsonl" > "$out/results.json"
PYTHONHASHSEED=103 python3 -B study.py "$out/replay.jsonl" > "$out/replay.json"
cmp "$out/cases.jsonl" "$out/replay.jsonl"
cmp "$out/results.json" "$out/replay.json"
if [[ -f results.json ]]; then
    cmp results.json "$out/results.json"
fi
sha256sum "$out/cases.jsonl" "$out/results.json"
