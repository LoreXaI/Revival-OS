#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG REVIVAL_SMB_AEAD_TIMINGS LD_PRELOAD LD_LIBRARY_PATH
: "${O:?fresh output directory}" "${HEADERS:?include tree}" "${REPLAY:?successful tx-buffers/verify.sh output}"
: "${CC:?ARM compiler}" "${QEMU:?qemu-arm}"
[[ $O == /* && $REPLAY == /* ]]
mkdir -m 700 "$O"
lab="$PWD/../../../docs/evidence/v1.91-rc1/tools/smb-datapath"
root="$REPLAY/root"
lib="$root/usr/lib"
(cd "$lab/tx-buffers" && sha256sum -c SHA256SUMS)
(cd "$lab/provider" && sha256sum -c SHA256SUMS)
(cd "$lib" && sha256sum -c - <<'HASHES'
6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4  revival/samba-cesa/libgnutls.so.30
0b0b5db34845c59d5842d41d644572bedae8e763a594e7512b360d47bce50bd7  samba/libcli-smb-common-private-samba.so
1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  libnettle.so.8
HASHES
)
flags=(-std=gnu11 -Wall -Wextra -Werror -I"$lab/tx-buffers" -I"$REPLAY" -I"$HEADERS" -pthread)
libs=(-l:libgnutls.so.30 -l:libnettle.so.8)
arm=("$QEMU" -cpu arm926 -L "$root" -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/lib
     -E LD_PRELOAD=/usr/lib/revival/samba-cesa/libgnutls.so.30)
for file in differential "$lab/provider/ccm-api"; do
    name=${file##*/}
    gcc "${flags[@]}" -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
        -fno-omit-frame-pointer "$file.c" "${libs[@]}" -o "$O/$name.host"
    "$CC" "${flags[@]}" -O2 -L"$lib/revival/samba-cesa" -L"$lib" \
        -Wl,-rpath-link,"$lib:$root/lib" "$file.c" "${libs[@]}" -o "$O/$name.arm"
    "${arm[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$O/$name.arm" > "$O/$name.loader"
    grep -F '/usr/lib/revival/samba-cesa/libgnutls.so.30' "$O/$name.loader"
    [[ $(grep -c 'libgnutls.so' "$O/$name.loader") == 1 ]]
    grep -F '/usr/lib/libnettle.so.8' "$O/$name.loader"
    if grep -F 'not found' "$O/$name.loader"; then exit 1; fi
done
python3 -B independent.py "$O/differential.host" | tee "$O/host.json"
python3 -B independent.py "${arm[@]}" "$O/differential.arm" | tee "$O/arm.json"
cmp "$O/host.json" "$O/arm.json"
"$O/ccm-api.host" | tee "$O/rfc.host.json"
"${arm[@]}" "$O/ccm-api.arm" | tee "$O/rfc.arm.json"
cmp "$lab/provider/arm.json" "$O/rfc.arm.json"
O="$O/pairs" bash "$lab/tx-pairs/verify.sh" > "$O/pairs.log"
cmp "$lab/tx-pairs/shape.csv" "$O/pairs/arm-shape.csv"
gcc "${flags[@]}" -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
    -fno-omit-frame-pointer "$lab/tx-buffers/check.c" "${libs[@]}" -ldl -o "$O/check"
"$O/check"
(cd "$REPLAY" && sha256sum -c - <<'HASHES'
c599541dccef6dc73c01e6239ce5703c5cdaae8af41ecdcc4acba45aa5b7f8bd  tx-buffers.arm.so
f141b924a53b9aa55198b69a43a33cd5c3a3495a3c3dbc7aa28364deea465734  check-samba.arm
a0415f0f1cb028b6068ecb26d22b3ca612b0c680897e0440a941a677829f4a38  check-errors.arm
HASHES
)
private=/usr/lib/revival/samba-cesa/libgnutls.so.30
samba=("$QEMU" -cpu arm926 -L "$root" -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/usr/lib/samba:/lib)
"${samba[@]}" -E LD_PRELOAD="$private" -E REVIVAL_SMB_TX=stream64 "$REPLAY/check-errors.arm"
for mode in stock stream32 stream96; do
    "${samba[@]}" -E LD_PRELOAD="$REPLAY/tx-buffers.arm.so:$private" -E REVIVAL_SMB_TX="$mode" "$REPLAY/check-samba.arm"
done
