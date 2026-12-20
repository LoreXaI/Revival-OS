#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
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
HASH
)
(cd "$lib" && sha256sum -c - <<'HASH'
1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  libnettle.so.8
HASH
)
python3 -B "$here/extract.py" "$tmp"
flags=(-std=c11 -O2 -Wall -Wextra -Werror -pthread "-I$HEADERS" "-I$tmp")
gcc "${flags[@]}" -c -fstack-usage "$here/tx.c" -o host.o
"$CC" "${flags[@]}" -c -fstack-usage "$here/tx.c" -o arm.o
cp host.su arm.su "$dst"
gcc "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie \
    "$here/test.c" -l:libnettle.so.8 -o host
"$CC" "${flags[@]}" "$here/test.c" "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" \
    -l:libnettle.so.8 -o arm
./host > "$dst/host.csv"
if [[ ${CHECK_HOST_AFALG:-0} == 1 ]]; then
    ./host host-aesni > "$dst/afalg.csv"
    diff -u <(cut -d, -f1-10 "$dst/host.csv") <(cut -d, -f1-10 "$dst/afalg.csv")
fi
run=("$QEMU" -cpu arm926 -L "$REPLAY/root" -E LD_LIBRARY_PATH=/usr/lib:/lib)
loaded=$("${run[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$tmp/arm")
grep -F 'libnettle.so.8 => /usr/lib/libnettle.so.8 ' <<< "$loaded"
"${run[@]}" "$tmp/arm" > "$dst/arm.csv"
cmp "$dst/arm.csv" "$dst/host.csv"
echo "PASS host ASan+UBSan and ARM926 differential"
gcc "${flags[@]}" "$here/trace.c" host.o -l:libnettle.so.8 -o trace
"$CC" "${flags[@]}" "$here/trace.c" arm.o "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" \
    -l:libnettle.so.8 -o trace-arm
./trace
"${run[@]}" "$tmp/trace-arm"
echo "PASS single READ with separate host and ARM926 objects"
if [[ ${CHECK_HOST_AFALG:-0} == 1 ]]; then
    strace -qq -c -e trace=socket,bind,setsockopt,accept4,sendmsg,recvfrom,close \
        -o counts.txt ./trace host-aesni
    awk '$NF ~ /^(socket|bind|setsockopt|accept4|sendmsg|recvfrom|close)$/ {
        if(NF!=5)exit 1
        print $NF "," $4
    }' counts.txt | sort > "$dst/syscalls.csv"
    for line in accept4,514 recvfrom,514 sendmsg,514 socket,2 bind,2 setsockopt,2; do
        grep -Fx "$line" "$dst/syscalls.csv"
    done
fi
