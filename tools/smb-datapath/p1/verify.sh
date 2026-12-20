#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_P1 REVIVAL_SMB_P1_LOG REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG REVIVAL_SMB_AEAD_TIMINGS
: "${O:?fresh absolute directory}" "${REPLAY:?successful tx-buffers/verify.sh output}"
: "${CC:?ARM compiler}" "${QEMU:?qemu-arm}" "${HEADERS:?includes}"
[[ $O = /* && $REPLAY = /* && $O != *[[:space:]]* && $O != *:* ]]
mkdir -m 700 "$O"
lab="$PWD/../../../docs/evidence/v1.91-rc1/tools/smb-datapath/tx-buffers"
(cd "$lab" && sha256sum -c SHA256SUMS)
root="$REPLAY/root"
lib="$root/usr/lib"
(cd "$REPLAY" && sha256sum -c - <<'HASHES'
e767f4fa213ed0409e46434920bb78ee34bb66baebd921145a2f8c25aed8ccca  smb2_signing.h
c1782d08c9a0ff5915cc8f9949c0b96e775d324c6c03f0eb0354ff45001bf564  smbd
0b0b5db34845c59d5842d41d644572bedae8e763a594e7512b360d47bce50bd7  root/usr/lib/samba/libcli-smb-common-private-samba.so
fd14504c3d48974f21ec6f07a1c6c0a121f76fed7fff70b58a15863112cee8e4  root/usr/lib/samba/libsmbd-base-private-samba.so
6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4  root/usr/lib/revival/samba-cesa/libgnutls.so.30
1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  root/usr/lib/libnettle.so.8
HASHES
)
sed -n '/^struct smb2_signing_key {$/,/^};$/p' "$REPLAY/smb2_signing.h" > "$O/signing-key.inc"
flags=(-std=gnu11 -Wall -Wextra -Werror -I"$O" -I"$HEADERS" -I"$lab" -pthread)
gcc "${flags[@]}" -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
    -fno-omit-frame-pointer check-host.c -l:libgnutls.so.30 -ldl -o "$O/check-host"
"$O/check-host"
libs=(-L"$lib/revival/samba-cesa" -L"$lib" -L"$lib/samba"
      -Wl,-rpath-link,"$lib:$lib/samba:$root/lib" -l:libgnutls.so.30 -ldl)
armflags=("${flags[@]}" -O2 -fstack-protector-strong -D_FORTIFY_SOURCE=2 -Wl,-z,now,-z,relro)
"$CC" "${armflags[@]}" -fPIC -shared -Wl,-z,defs reuse.c "${libs[@]}" -o "$O/p1.arm.so"
"$CC" "${armflags[@]}" check-arm.c -l:libcli-smb-common-private-samba.so "${libs[@]}" -o "$O/check.arm"
"$CC" "${armflags[@]}" check-host.c "${libs[@]}" -o "$O/check-life.arm"
private=/usr/lib/revival/samba-cesa/libgnutls.so.30
arm=("$QEMU" -cpu arm926 -L "$root")
"${arm[@]}" -E LD_TRACE_LOADED_OBJECTS=1 -E LD_PRELOAD="$O/p1.arm.so" "$REPLAY/smbd" > "$O/loader.txt"
grep -Fq "$private" "$O/loader.txt"
[[ $(grep -c 'libgnutls.so' "$O/loader.txt") == 1 ]]
if grep -F 'not found' "$O/loader.txt"; then exit 1; fi
arm+=(-E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib)
"${arm[@]}" -E LD_PRELOAD="$private" "$O/check-life.arm" --report-emulation
arm+=(-E LD_PRELOAD="$O/p1.arm.so:$private")
for mode in stock reuse; do
    log="$O/$mode.csv"
    install -m 600 /dev/null "$log"
    "${arm[@]}" -E REVIVAL_SMB_P1="$mode" -E REVIVAL_SMB_P1_LOG="$log" "$O/check.arm"
    "${arm[@]}" -E REVIVAL_SMB_P1="$mode" "$O/check.arm"
done
sha256sum "$O/p1.arm.so"
python3 -B - "$O" <<'PY'
from account import reduce_log
import csv
from pathlib import Path
import sys
for mode in ("stock","reuse"):
    with (Path(sys.argv[1]) / (mode+".csv")).open() as stream:
        rows = list(csv.reader(stream))
    expected = [d+80 for d in (122880,1,15,16,17,65536,122879,122880)]
    result = reduce_log(rows, expected, mode)
    assert result["model"]["calls"] == 8
    for bad in (rows[1:], rows + [rows[-1]], [rows[0][:2]+["-1"]+rows[0][3:]] + rows[1:]):
        try:
            reduce_log(bad, expected, mode)
        except ValueError:
            continue
        raise AssertionError("accepted incomplete or failed trace")
    print(mode, "coverage, routes and exclusions OK")
PY
python3 -B account.py
gcc "${flags[@]}" -O2 native.c -o "$O/native.host"
"$O/native.host"
"$CC" "${armflags[@]}" native.c -o "$O/native.arm"
rc=0
"$QEMU" -cpu arm926 -L "$root" "$O/native.arm" || rc=$?
if [[ $rc == 7 ]]; then
    echo 'QEMU DONTFORK not effective. Native exit=0 remains mandatory.'
elif [[ $rc != 0 ]]; then
    exit "$rc"
fi
sha256sum "$O/native.arm"
python3 -B generate.py --cc "$CC" --out "$O/launch"
python3 -B check-guard.py
(cd "$O" && sha256sum p1.arm.so native.arm launch/serve-*-clean launch/serve-*-probe > arm.sha256)
if [[ -f arm.sha256 ]]; then cmp arm.sha256 "$O/arm.sha256"; fi
