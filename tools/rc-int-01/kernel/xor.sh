#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
work=$(realpath -e "$1")
dest=$(realpath -e "$2")
test -f "$work/rc-pair.complete"
test -f "$dest/R0/SHA256SUMS"
arm=$XOR_REPO/tools/async-tx-dma/arm
source "$XOR_REPO/tools/ethernet-consolidation/env.sh"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$work"
for phase in OFF ON transport review; do
    bash "$arm/build.sh" "$work" "$phase"
done
# This also validates the old minimal lab archive. It never leaves scratch.
python3 "$arm/verify.py" "$work" "$arm/reports"
for side in OFF ON; do
    profile=X0
    if [[ $side = ON ]]; then profile=X1; fi
    mkdir "$dest/$profile"
    cp -a "$work/stage-$side" "$dest/$profile/modroot"
    python3 "$here/../ethernet/apply.py" "$work/src" R0 --require R0 > "$dest/$profile/driver.json"
    python3 "$here/bundle.py" "$profile" "$work/$side" "$dest/$profile"
done
