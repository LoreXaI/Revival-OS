#!/bin/sh
set -eu
cd "$(dirname "$0")"
actual=$(python3 -B replay.py "$@")
test "$actual" = "$(cat expected.json)"
echo 'TX DMA lifecycle PASS'
