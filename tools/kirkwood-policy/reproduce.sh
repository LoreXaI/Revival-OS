#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Local files and Git objects only. No fetching, switching of existing
# worktrees, training on the held-out family or installation.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH
cd "$(dirname "$0")"
policy=$(pwd -P)
root=$(git rev-parse --show-toplevel)
k5=d2e34187354970327c84348bb04cd34e37b64ccb
sim06=19cd810b9889dd8fa4da3cf3ac3046dc98fced6c
sata06=e59c357c24b91d59f337e7b0a034f603fa247321
lock=e322b00cf7f102d41a3aeef3c0d84efb86ce5e2016fe3a20d2c9763d7fc5debc
arbiter=docs/evidence/v1.91-rc1/sata-mv/k6/arbiter.py
for sha in "$k5" "$sim06" "$sata06"; do
    git cat-file -e "$sha^{commit}"
done
git diff --exit-code "$k5" -- ../kirkwood-sim
out=$(mktemp -d)
printf 'Output ML-01 %s\n' "$out"
git clone --quiet --local --shared --no-checkout "$root" "$out/base"
git -C "$out/base" checkout --quiet --detach "$k5"
git -C "$root" archive "$sim06" tools/kirkwood-sim | tar -xf - -C "$out"
git -C "$root" show "$sata06:$arbiter" >"$out/arbiter.py"
(
    cd "$out/base/tools/kirkwood-sim"
    python3 sim05.py full "$out/full5" >"$out/full5.log"
    python3 sim05.py validate "$out/full5" >"$out/verify5.log"
)
(
    cd "$out/tools/kirkwood-sim"
    python3 -m k6.sim06 "$out/sim06" --arbiter "$out/arbiter.py" >"$out/sim06.log"
)
cd "$policy"
python3 -m unittest -v
for split in train validation; do
    python3 pilot.py "$out/ml" "$split"
done
test "$(python3 experiment.py fit "$out/ml" "$out/full5" "$out/sim06")" = "$lock"
cmp results/lock.json "$out/ml/lock.json"
python3 pilot.py "$out/ml" test
python3 experiment.py test "$out/ml" "$lock"
for file in results/*; do
    cmp "$file" "$out/ml/${file##*/}"
done
sha256sum "$out/ml/manifest.json"
