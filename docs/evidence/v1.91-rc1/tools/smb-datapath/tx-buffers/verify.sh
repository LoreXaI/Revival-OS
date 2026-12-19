#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG REVIVAL_SMB_AEAD_TIMINGS
: "${O:?new absolute path without spaces}" "${R4_ROOT:?r4 candidate.ext4}" "${QEMU:?qemu-arm}" "${SMB_HEADER:?Samba 4.22.11 libcli/smb/smb2_signing.h}"
[[ $O == /* && $O != *[[:space:]]* && $O != *:* && $O != *,* ]]
mkdir -m 700 "$O"
export ROOTFS="$O/root"
mkdir -p "$ROOTFS/usr"
printf '%s  %s\n' 65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc "$R4_ROOT" | sha256sum -c -
cp "$SMB_HEADER" "$O/smb2_signing.h"
# Unprivileged rdump can warn about skipped chowns. Verify files by digest.
for d in lib usr/lib; do
    debugfs -R "rdump /$d $ROOTFS/$(dirname "$d")" "$R4_ROOT" 2>> "$O/debugfs.log"
done
debugfs -R "dump /usr/libexec/revival/samba-cesa/smbd $O/smbd" "$R4_ROOT"
printf '%s  %s\n' c1782d08c9a0ff5915cc8f9949c0b96e775d324c6c03f0eb0354ff45001bf564 "$O/smbd" | sha256sum -c -
chmod 700 "$O/smbd"
bash build.sh
gcc -I"$HEADERS" -I"$O" -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined \
    -fno-sanitize-recover=all -fno-omit-frame-pointer check.c -l:libgnutls.so.30 \
    -l:libnettle.so.8 -ldl -pthread -o "$O/check"
"$O/check"
arm=("$QEMU" -cpu arm926 -L "$ROOTFS")
preload="$O/aead-timing.arm.so:$O/tx-buffers.arm.so"
"${arm[@]}" -E LD_TRACE_LOADED_OBJECTS=1 -E LD_PRELOAD="$preload" "$O/smbd" > "$O/loader.txt"
grep -F '/usr/lib/revival/samba-cesa/libgnutls.so.30' "$O/loader.txt"
[[ $(grep -c 'libgnutls.so' "$O/loader.txt") == 1 ]]
if grep -F 'not found' "$O/loader.txt"; then exit 1; fi
arm+=(-E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib)
private_gnutls=/usr/lib/revival/samba-cesa/libgnutls.so.30
for probe in check-errors check-samba; do
    probe_preload="$private_gnutls"
    if [[ $probe == check-samba ]]; then probe_preload="$preload:$private_gnutls"; fi
    "${arm[@]}" -E LD_TRACE_LOADED_OBJECTS=1 -E LD_PRELOAD="$probe_preload" \
        "$O/$probe.arm" > "$O/$probe-loader.txt"
    grep -F "$private_gnutls" "$O/$probe-loader.txt"
    [[ $(grep -c 'libgnutls.so' "$O/$probe-loader.txt") == 1 ]]
    if grep -F 'not found' "$O/$probe-loader.txt"; then exit 1; fi
done
"${arm[@]}" -E LD_PRELOAD="$private_gnutls" -E REVIVAL_SMB_TX=stream64 "$O/check-errors.arm"
preload="$preload:$private_gnutls"
for mode in stock gather stream96 stream128 stream64 stream32; do
    log="$O/$mode.csv"
    timing="$O/$mode-timing.csv"
    install -m 600 /dev/null "$log"
    install -m 600 /dev/null "$timing"
    "${arm[@]}" -E LD_PRELOAD="$preload" -E REVIVAL_SMB_AEAD_TIMINGS="$timing" \
        -E REVIVAL_SMB_TX="$mode" -E REVIVAL_SMB_TX_LOG="$log" "$O/check-samba.arm"
done
python3 - "$O" <<'PY'
import csv
import pathlib
import sys

out = pathlib.Path(sys.argv[1])
with (out / 'summary.csv').open('w', newline='') as f:
    summary = csv.writer(f, lineterminator='\n')
    summary.writerow(['mode','read_bytes','explicit_message_copies','realloc_calls',
                      'workspace_bytes','batches','encrypt_calls'])
    for mode in ('stock','gather','stream96','stream128','stream64','stream32'):
        rows = list(csv.reader((out / (mode+'.csv')).read_text().splitlines()))
        timing = list(csv.reader((out / (mode+'-timing.csv')).read_text().splitlines()))
        assert len(rows) == len(timing) == 5
        route = 'stream' if mode.startswith('stream') else mode
        assert [r[0] for r in rows] == ['control','small',route,route,route]
        for r, t in zip(rows, timing):
            assert len(r) == 16 and r[3] == t[5] == '0' and t[3] == r[2]
            assert int(t[0]) <= int(r[9]) <= int(t[1])
        row = rows[-1]
        assert int(row[2]) == 8388688
        if route == 'stream':
            limit = int(mode[6:])*1024
            batches = (8388688+limit-1)//limit
            assert int(row[1]) == limit
            assert list(map(int,row[4:9])) == [0,0,232,batches,batches+2]
        elif route == 'gather':
            assert list(map(int,row[4:9])) == [16777376,3,8388736,0,1]
        else:
            # check-samba.c asserted stock counts directly against the observer.
            row[4:9] = ['16777376','3','8388736','','']
        summary.writerow([mode,8388608]+row[4:9])
PY
cat "$O/summary.csv"
