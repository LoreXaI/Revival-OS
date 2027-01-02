#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
cd "$(dirname "$0")/.."
dest=${1:-../../wiki/docs/testing/evidence/align-01/v1}
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
export OPENBLAS_NUM_THREADS=1
check() {
    id=$1
    mod=$2
    shift 2
    python3 -B -m "align01.$mod" "$@" > "$out/$id.json"
    cmp "$out/$id.json" "$dest/$id.json"
    echo "$id OK"
}
check validation engine
check grid search 6
for item in challenge robust clients mixed paired offsets network smb; do
    check "$item" "$item"
done
check summary robust "$out"
check tails tails "$out"
