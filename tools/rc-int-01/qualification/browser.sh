#!/bin/bash
# Exercise the UI fixture against the p1 assets, using only loopback services.
set -euo pipefail
umask 077
unset PYTHONOPTIMIZE
public=$(realpath "${1:?extracted public/}")
out=$(realpath -m "${2:?new output}")
mkdir "$out"
cd "$(dirname "$0")"/../../../ui/phase4
(cd "$public"; find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$out/assets.sha256"
for case in test-settings.py test-dashboard-polling.py; do
    if ! python3 -B "$case" --public "$public" >"$out/$case.log" 2>&1; then
        tail -10 "$out/$case.log" >&2
        exit 1
    fi
    grep '^PASS ' "$out/$case.log"
    echo "$case $(sha256sum "$case" | cut -d' ' -f1) $(sha256sum "$out/$case.log" | cut -d' ' -f1)" >> "$out/receipts"
done
(cd "$public"; sha256sum --quiet -c "$out/assets.sha256")
