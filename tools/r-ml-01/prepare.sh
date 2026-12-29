#!/bin/bash
# Apply only previously qualified transformations, never compile their intermediate images.
set -euo pipefail
out=$(realpath "$1")
tree=$(realpath "$2")
src=$(realpath "$(dirname "$0")")
j="$src/../raid1-opt-01/guest/pacing"
i="$j/resume/idle"
cd "$tree"
for f in drivers/md/md.c kernel/sched/core.c block/bio.c fs/iomap/direct-io.c drivers/md/raid1.c;do
    test ! -L "$f"
    test "$(stat -c '%d:%i' "$f")" != "$(stat -c '%d:%i' "$out/lab-results/raid1-opt-01/c/build/linux-6.12.119/$f")"
done
python3 -B "$j/control.py" "$tree" "$out/worktrees/kirkwood-sim/tools/kirkwood-sim/sim08/release"
python3 -B "$j/resume/inject.py" "$tree"
python3 -B "$j/resume/ramp.py" build "$tree"
python3 -B "$i/inject_idle.py" "$tree"
python3 -B "$i/adapt.py" "$tree"
python3 -B "$i/validate/third.py" "$tree"
python3 -B "$i/validate/write/filter.py" "$tree"
grep -v zImage "$i/validate/write/filter.sha256"|sha256sum --quiet -c -
