#!/bin/bash
# New scratch directories only. All target packaging is offline.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
export PYTHONDONTWRITEBYTECODE=1
work=$(realpath -m "$1")
dest=$(realpath -m "$2")
arm=$XOR_REPO/tools/async-tx-dma/arm
source "$XOR_REPO/tools/ethernet-consolidation/env.sh"
export REVIVAL_JOBS=$JOBS
[[ $work = /* && $dest = /* && $work != "$dest" ]]
[[ $(git -C "$XOR_REPO" rev-parse HEAD) = 69f765eca8aa67ee07dc12d0590006484b780ba4 ]]
git -C "$XOR_REPO" diff --exit-code HEAD -- tools/async-tx-dma/arm tools/ethernet-consolidation
git -C "$repo" diff --exit-code 71e19781e4201df817714b7ea17e2b5a3f271e82 -- \
    buildroot/board/ts419/patches/linux buildroot/full-system/kernel \
    kit/build-kernel.sh kernel/patches/6.12/series
mkdir "$work" "$dest"
export TMPDIR="$work"
python3 "$arm/audit.py" "$work" inputs
cmp "$arm/reports/inputs.json" "$work/reports/inputs.json"
# Pin the actual candidate series and run the unchanged kit SHA and ABI checks.
cd "$repo"
while read -r patch; do
    cmp "$patch" "$XOR_REPO/$patch"
done < kernel/patches/6.12/series
bash kit/build-kernel.sh --raid-modules "$LINUX_ARCHIVE" "$(dirname "$CROSS_COMPILE")" \
    "$LCD_NET" "$INCUMBENT" "$work/historical"
cmp "$work/historical/kernel/.config" "$XOR_REPO/tools/ethernet-consolidation/lcd.config"
python3 buildroot/full-system/kernel/check-raid-modules.py --lcd-r4 \
    "$work/historical/kernel/modroot/lib/modules/${INCUMBENT##*/}" --image "$P1"
touch "$work/REF.complete"
bash "$arm/build.sh" "$work" pair
python3 "$here/../ethernet/apply.py" "$work/src" R0 --require R0 > "$dest/paired-driver.json"
touch "$work/rc-pair.complete"
