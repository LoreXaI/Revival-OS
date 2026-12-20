#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath -m "${1:?new output directory}")
mkdir "$out"
git show c2403f3146e865f13e501bf7e735fe12d531b3e0:tools/kirkwood-sim/k6/examples/provider/production.json > "$out/production.json"
python3 -B -m unittest ml03.test_campaign ml03.test_napi ml03.test_frontier
python3 -B -m ml03.campaign dev "$out/production.json" "$out/run"
cmp "$out/run/gate.json" ml03/results/gate.json
python3 -B -m ml03.campaign test "$out/production.json" "$out/run"
cmp "$out/run/final.json" ml03/results/final.json
python3 -B -m ml03.review "$out/run" final "$out/report"
for result in effects.tsv review.json; do
    cmp "$out/report/$result" "ml03/results/$result"
done
if [[ -n ${TREE:-} ]]; then
    python3 -B -m ml03.host "$TREE" "$out/check.json"
    cmp ml03/results/check.json "$out/check.json"
fi
