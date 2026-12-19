#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
./build.sh
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
if [ "$#" -gt 0 ]; then
    client=$(realpath "$1")
    LD_BIND_NOW=1 LD_DEBUG=bindings ./trace-get "$tmp"/start.csv /dev/null "$client" --version 2>&1 |
        grep -E 'binding file .*timeline.so.*(cli_pull|smb2cli_)' > "$tmp"/bindings
    test "$(grep -c ' to .*/timeline.so ' "$tmp"/bindings)" -eq 4
    echo 'Pinned client ABI bindings OK'
fi
gcc -Wall -Werror -fPIC -shared fixture.c -o "$tmp"/libmock.so
gcc -Wall -Werror -DDRIVER fixture.c -L"$tmp" -lmock -Wl,-rpath,'$ORIGIN' -o "$tmp"/driver
R4_TIMELINE="$tmp"/events.csv R4_LOCAL_GET="$tmp"/download LD_PRELOAD="$PWD/timeline.so" "$tmp"/driver
cmp -n 139264 "$tmp"/download /dev/zero
./reduce_timeline.py "$tmp"/events.csv > "$tmp"/fixture.json
python3 - "$tmp" <<'PY'
from reduce_timeline import rows,reduce
import json
from pathlib import Path
import sys
folder = Path(sys.argv[1])
f = folder / 'events.csv'
m = json.loads((folder / 'fixture.json').read_text())
assert m['delivered']==139264 and m['peak_depth']==2 and m['peak_bytes']==131072
assert m['blocked_checks']==1 and m['zero_after_submit']==1 and m['debit_counts']=={'1':3}
assert m['out_of_order']==[2] and m['unresolved']==[] and m['full_read_count']==2
assert m['gaps'][0]['completed']==[2,1] and not m['errors']
ev=rows(f)
cut=next(a['stat_ns'] for a in ev if a['event']=='recv')
short=reduce(f, ev[0]['start_ns']-100000, cut)
assert short['unresolved']==[1] and short['delivered']==0 and short['excluded_late']>0
assert short['begin_us']==100 and short['gaps'][0]['boundary']=='deadline'
assert short['gaps'][0]['active_at_end']==[1]
print('ABI fixture, ordering, credit block, file growth, censored window OK')
PY
