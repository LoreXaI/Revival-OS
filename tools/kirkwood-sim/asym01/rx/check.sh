#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
base=${1:-"$here/../../../../wiki/docs/testing/evidence/eth06"}
exec python3 -B "$here/test_rx.py" "$base"
