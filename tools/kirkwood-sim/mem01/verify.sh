#!/bin/bash
# Run only on an offline host released for experiments.
set -euo pipefail
cd "$(dirname "$0")"
out=$(realpath -m "${1:?output directory}")
mode=${2:-quick}
mkdir -p "$out"
export PYTHONDONTWRITEBYTECODE=1
python3 -B samples.py
python3 -B -m unittest model.test_model
python3 -B campaign.py pilot "$out/run" --jobs 1
cmp "$out/run/pilot.json" results/pilot.json
if [[ $mode == quick ]]; then exit 0; fi
if [[ $mode != full && $mode != replay ]]; then exit 2; fi
scratch=$(mktemp -d "$out/check.XXXXXXXX")
bash model/verify.sh "$scratch/model"
bash storage/verify.sh "$scratch/storage" "$(git rev-parse --show-toplevel)"
python3 -B evidence.py > "$scratch/physical.json"
cmp "$scratch/physical.json" results/physical.json
if [[ $mode == full ]]; then
    bash hardware.sh "$scratch/arm" "${LINUX:?}" "${DONOR:?}" "${BUILD:?}"
    git -C "$(git rev-parse --show-toplevel)" archive 73a727824138d6410ce479260c6f961c47977ed6 tools/kirkwood-policy tools/kirkwood-sim | tar -xf - -C "$scratch"
    GIT_DIR=$(git rev-parse --absolute-git-dir) bash "$scratch/tools/kirkwood-policy/ml03/replay.sh" "$scratch/history"
    python3 -B history.py "$scratch/history/run" > "$scratch/ml03.json"
    cmp "$scratch/ml03.json" results/ml03.json
fi
python3 -B campaign.py dev "$out/run" --jobs "${JOBS:-2}"
python3 -B assess.py "$out/run" dev
cmp "$out/run/gate.json" results/gate.json
python3 -B campaign.py test "$out/run" --jobs "${JOBS:-2}"
python3 -B assess.py "$out/run" test
for study in stress feedback panels graphs ablate diagnose outlook; do python3 -B "$study.py" "$out/run"; done
(cd "$out/run" && sha256sum -c "$OLDPWD/results/SHA256SUMS")
bash copy/verify.sh "$scratch/copy"
python3 -B -m unittest -v frag.test_frag
python3 -B -m frag.panel > "$scratch/frag.json"
cmp "$scratch/frag.json" frag/panel.json
python3 -B hybrid.py "$out/hybrid" "${JOBS:-2}"
for name in summary.tsv manifest.json; do cmp "$out/hybrid/$name" "results/hybrid/$name"; done
python3 -B joint.py "$out/hybrid"
for name in joint.tsv accept.svg; do cmp "$out/hybrid/$name" "results/hybrid/$name"; done
