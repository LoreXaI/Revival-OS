#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# No network or deployment. Local native/ARM synthetic cases only.
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_TX
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}" "${REPLAY:?}"
here=$(cd "$(dirname "$0")" && pwd)
dst=${1:?output directory}
mkdir -p "$dst"
dst=$(cd "$dst" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
lib=$REPLAY/root/usr/lib
(cd "$HEADERS" && sha256sum -c "$here/../headers.sha256" && sha256sum -c - <<'HASH'
e5f50e687f42d1176aa685818981d632780098df79e3a26f927b3f72efdc22f0  nettle/memxor.h
8ebe43c9fda756ced830e07cce163250dea96b8bfc5e75b7407189e5e3a31625  nettle/cbc.h
74ed79ebef787eeaeaebec1c9bbe8d3100ddfa4940d7c0cf8047d4e286232635  nettle/sha2.h
HASH
)
(cd "$lib" && sha256sum -c - <<'HASH'
1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  libnettle.so.8
HASH
)
python3 -B "$here/extract.py" "$tmp"
flags=(-std=c11 -O2 -Wall -Wextra -Werror "-I$HEADERS" "-I$tmp" "$here/probe.c")
gcc "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie \
    -l:libnettle.so.8 -o host
"$CC" "${flags[@]}" -fPIE -pie -fstack-protector-strong -D_FORTIFY_SOURCE=2 \
    -Wl,-z,relro,-z,now,-z,noexecstack "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" \
    -l:libnettle.so.8 -o native-probe.arm
run=("$QEMU" -cpu arm926 -L "$REPLAY/root" -E LD_LIBRARY_PATH=/usr/lib:/lib)
loaded=$("${run[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$tmp/native-probe.arm")
grep -F 'libnettle.so.8 => /usr/lib/libnettle.so.8 ' <<< "$loaded"
readelf -d native-probe.arm | grep NEEDED
trial() {
    local target=$1 provider=$2 kib=$3 stage=$4
    shift 4
    local report="$dst/$target-$provider-$kib-$stage.json"
    "$@" "$provider" "$kib" "$stage" > "$report"
    python3 -B "$here/check-probe.py" "$provider" "$kib" "$stage" < "$report"
}
for kib in 32 120; do
    for stage in kat edge full; do
        trial host nettle "$kib" "$stage" ./host
        if [[ ${CHECK_HOST_AFALG:-0} == 1 ]]; then
            trial host host-aesni "$kib" "$stage" ./host
        fi
        trial arm926 nettle "$kib" "$stage" "${run[@]}" "$tmp/native-probe.arm"
    done
done
install -m 0700 native-probe.arm "$dst/native-probe.arm"
(cd "$dst" && sha256sum native-probe.arm)
