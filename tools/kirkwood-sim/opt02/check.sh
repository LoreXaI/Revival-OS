#!/bin/bash
# Public replay from a checkout with the baseline commit and no network.
set -euo pipefail
cd "$(dirname "$0")"
ev=$(realpath ../../../wiki/docs/testing/evidence)
for d in nfs http tx;do (cd "$d"; sha256sum --quiet -c SHA256SUMS);done
python3 -B replay.py
(cd nfs; python3 -B test_native.py | cmp - native.json)
(cd http; python3 -B geometry.py "$ev/eth06/paths-88-v1/paths.json" report.json stream.txt | cmp - summary.json
python3 -B policy_test.py)
(cd tx; python3 -B replay.py "$ev/eth06/t0-85-v1/observed.json" | cmp - sensitivity.json
python3 -B frames.py "$ev" | cmp - frames.json)
echo 'OPT-02 replay OK'
