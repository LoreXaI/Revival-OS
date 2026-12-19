#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
cd "$(dirname "$0")"
export LC_ALL=C
unset REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX REVIVAL_SMB_TX_LOG LD_PRELOAD LD_LIBRARY_PATH
: "${O:?fresh output directory}" "${HEADERS:?include tree}" "${REPLAY:?successful tx-buffers/verify.sh output}"
: "${CC:?ARM compiler}" "${QEMU:?qemu-arm}"
[[ $O == /* && $REPLAY == /* ]]
mkdir -m 700 "$O"
(cd ../tx-buffers && sha256sum -c SHA256SUMS)
cmp ../tx-buffers/summary.csv "$REPLAY/summary.csv"
root="$REPLAY/root"
lib="$root/usr/lib"
(cd "$lib" && sha256sum -c - <<'HASHES'
6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4  revival/samba-cesa/libgnutls.so.30
1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  libnettle.so.8
HASHES
)
flags=(-std=gnu11 -Wall -Wextra -Werror -I"$REPLAY" -I"$HEADERS" -pthread
       -fno-builtin-memcpy -Wl,--wrap=nettle_ccm_aes128_encrypt)
libs=(-l:libgnutls.so.30 -l:libnettle.so.8)
gcc "${flags[@]}" -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
    -fno-omit-frame-pointer pairs.c "${libs[@]}" -o "$O/host"
"$O/host" > "$O/host.csv"
"$CC" "${flags[@]}" -O2 -L"$lib/revival/samba-cesa" -L"$lib" \
    -Wl,-rpath-link,"$lib:$root/lib" pairs.c "${libs[@]}" -o "$O/arm"
private=/usr/lib/revival/samba-cesa/libgnutls.so.30
arm=("$QEMU" -cpu arm926 -L "$root" -E LD_LIBRARY_PATH=/usr/lib/revival/samba-cesa:/usr/lib:/lib
     -E LD_PRELOAD="$private")
"${arm[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$O/arm" > "$O/loader.txt"
grep -F "$private" "$O/loader.txt"
[[ $(grep -c 'libgnutls.so' "$O/loader.txt") == 1 ]]
grep -F '/usr/lib/libnettle.so.8' "$O/loader.txt"
if grep -F 'not found' "$O/loader.txt"; then exit 1; fi
"${arm[@]}" "$O/arm" > "$O/arm.csv"
for arch in arm host; do
    [[ $(wc -l < "$O/$arch.csv") == 33 ]]
    cut -d, -f1-9 "$O/$arch.csv" > "$O/$arch-shape.csv"
done
cmp "$O/arm-shape.csv" "$O/host-shape.csv"
cat "$O/arm-shape.csv"
