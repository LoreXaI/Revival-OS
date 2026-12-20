#!/bin/sh
set -eu
dest=${1:?provide absolute output path}
case "$dest" in /*) ;; *) echo "absolute path required" >&2; exit 1 ;; esac
cd "$(dirname "$0")"
python3 -B test_copy.py -v
PYTHONHASHSEED=11 python3 -B study.py "$dest/a"
PYTHONHASHSEED=71 python3 -B study.py "$dest/b"
cmp "$dest/a/results.csv" "$dest/b/results.csv"
cmp "$dest/a/summary.json" "$dest/b/summary.json"
if [ -f summary.json ]; then
    cmp summary.json "$dest/a/summary.json"
fi
