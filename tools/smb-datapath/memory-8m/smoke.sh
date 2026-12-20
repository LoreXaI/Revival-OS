#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
: "${QEMU:?qemu-arm executable}" "${O:?absolute verified tx-buffers replay directory}"
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG REVIVAL_SMB_AEAD_TIMINGS
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
umask 077
flags=(-O2 -Wall -Wextra -Werror)
cc "${flags[@]}" -fPIC -shared aead-faults.c -ldl -o "$tmp/host.so"
cc "${flags[@]}" -fPIC -shared -DSTUB smoke.c -o "$tmp/stub.so"
cc "${flags[@]}" smoke.c "$tmp/stub.so" -o "$tmp/smoke"
: > "$tmp/stub.csv"
LD_PRELOAD="$tmp/host.so" "$tmp/smoke"
REVIVAL_SMB_AEAD_TIMINGS="$tmp/stub.csv" LD_PRELOAD="$tmp/host.so" "$tmp/smoke"
awk -F, 'NF!=22 || $6!=-91 || $15!=1 || $16!=32 {bad=1} END{exit bad || NR!=3}' "$tmp/stub.csv"
echo "Host stub error and errno OK"
: > "$tmp/arm.csv"
private=/usr/lib/revival/samba-cesa/libgnutls.so.30
preload="$PWD/b1-faults.arm.so:$O/tx-buffers.arm.so:$private"
arm=("$QEMU" -cpu arm926 -L "$O/root" -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib
     -E LD_PRELOAD="$preload" -E REVIVAL_SMB_AEAD_TIMINGS="$tmp/arm.csv" -E REVIVAL_SMB_TX=stock)
"${arm[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$O/check-samba.arm" > "$tmp/loader"
test "$(grep -c libgnutls.so "$tmp/loader")" = 1
grep -Fq "$private" "$tmp/loader"
if grep -q 'not found' "$tmp/loader"; then exit 1; fi
"${arm[@]}" "$O/check-samba.arm"
python3 -B - "$tmp/arm.csv" <<'PY'
import sys
import fault_probe
with open(sys.argv[1]) as file:
    rows = [list(map(int, line.split(","))) for line in file]
assert len(rows) == 5 and all(len(r) == 22 and r[5] == 0 and r[15] == r[3] for r in rows)
for major in (False, True):
    fault_probe.split_faults([r[6:] for r in rows], major)
print("Five ARM926 software calls with nested observer OK")
PY
