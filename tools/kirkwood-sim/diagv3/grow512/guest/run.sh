#!/bin/sh
# Private regular-file guest only, no NIC. The kernel SHA comes from its builder.
set -eu
umask 077
cd "$(dirname "$0")"
kind=$1 dest=$2 kernel_sha=$3
shift 3
case "$kind" in local|nfs|boundary) ;; *) exit 2 ;; esac
kit=$TMPDIR/$kind
test ! -e "$dest" && test ! -e "$dest.log" || exit 1
python3 -B - "$kernel_sha" "$@" <<'PY'
from pathlib import Path
import sys
sha=sys.argv.pop(1)
v=Path('../../ra/closure/verify_ra_inputs.py')
s=v.read_text()
old='b79282fc5c88b59222dbad7ea0eb7b2e0cffd8f333bfb148c8eaeb7ce38b9649'
if s.count(old)!=1 or sha!="f1c18d77efa6f5fc7b84c5f4b0fc6a5d2a8ec5e842f46bb3bf93e140e1879a69":
    raise ValueError("unexpected guest kernel")
exec(compile(s.replace(old,sha),str(v),'exec'))
PY
python3 -B "$kit/guest.py" "$@" "$dest" >"$dest.log" 2>&1
mkdir "$dest/kit"
cp "$kit/fixture.c" "$kit/guest.py" "$kit/guest.sh" "$dest/kit/"
python3 -B ../../ra/extract.py "$dest" >"$dest/report.json"
