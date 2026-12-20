#!/bin/bash
# Keep automated host checks on temporary roots, without a network or guest.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
umask 077
out=$(realpath -m "${1:?new output}")
mkdir "$out"
cd "$(dirname "$0")"/../../../buildroot/full-system
for p in storage-layout/test-raid-{boot,assemble,rejoin}.py storage-maintenance/test-scheduler.py \
    storage-events/test-storage-events.py storage-protection/test-storage-protection-actions.py \
    test-storage-health.py test-raid-write-autostart.py; do
    log="$out/$(basename "$p").log"
    if ! python3 -B "$p" > "$log" 2>&1; then
        tail -10 "$log" >&2
        exit 1
    fi
    echo "$p $(sha256sum "$p" | cut -d' ' -f1) $(sha256sum "$log" | cut -d' ' -f1)" | tee -a "$out/receipts"
done
