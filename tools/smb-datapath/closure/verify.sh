#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG REVIVAL_SMB_AEAD_TIMINGS LD_PRELOAD LD_LIBRARY_PATH
: "${O:?fresh absolute directory}" "${REPLAY:?successful tx-buffers/verify.sh output}"
: "${CC:?ARM compiler}" "${HEADERS:?includes}" "${QEMU:?qemu-arm}"
[[ $O = /* && $REPLAY = /* ]]
mkdir -m 700 "$O"
lab="$PWD/../../../docs/evidence/v1.91-rc1/tools/smb-datapath/tx-buffers"
(cd "$lab" && sha256sum -c SHA256SUMS)
root="$REPLAY/root"
lib="$root/usr/lib"
cp "$REPLAY/smb2_signing.h" "$O/"
ROOTFS="$root" bash "$lab/build.sh"
(cd "$O" && echo 'c599541dccef6dc73c01e6239ce5703c5cdaae8af41ecdcc4acba45aa5b7f8bd  tx-buffers.arm.so' | sha256sum -c -)
"$CC" -std=gnu11 -Wall -Wextra -Werror -O2 -I"$O" -I"$HEADERS" -I"$lab" shapes.c \
    -L"$lib/revival/samba-cesa" -L"$lib" -L"$lib/samba" -Wl,-rpath-link,"$lib:$lib/samba:$root/lib" \
    -l:libcli-smb-common-private-samba.so -l:libgnutls.so.30 -o "$O/shapes.arm"
for mode in stock stream32; do
    log="$O/$mode.csv"
    install -m 600 /dev/null "$log"
    "$QEMU" -cpu arm926 -L "$root" -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib \
        -E LD_PRELOAD="$O/tx-buffers.arm.so:/usr/lib/revival/samba-cesa/libgnutls.so.30" \
        -E REVIVAL_SMB_TX="$mode" -E REVIVAL_SMB_TX_LOG="$log" "$O/shapes.arm"
    python3 -B - "$mode" "$log" <<'PY'
import csv
import sys
route = "stream" if sys.argv[1] == "stream32" else "stock"
with open(sys.argv[2]) as stream:
    rows = list(csv.reader(stream))
expected = ["small"]*5 + [route]*4 + ["layout","shape","shape","control"] + ["small"]*3 + [route]
if ([r[0] for r in rows] != expected or any(len(r) != 16 or (int(r[3]) < 0) != (13 <= i < 16)
                                           for i, r in enumerate(rows))):
    raise ValueError("unexpected route or result")
if route == "stream" and rows[-1][4:9] != ["0","0","232","257","259"]:
    raise ValueError("stream32 full READ")
print(sys.argv[1], "routes OK")
PY
done
