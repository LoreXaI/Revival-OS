#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
(cd "$here" && sha256sum -c SHA256SUMS)
python3 -B "$here/replay.py" | cmp - "$here/expected.json"
case $# in
    0) ;;
    1) python3 -B "$here/verify.py" "$1";;
    *) echo "usage: $0 [H3/96 mv643xx_eth.c]" >&2; exit 2;;
esac
echo 'MAP2 offline PASS'
