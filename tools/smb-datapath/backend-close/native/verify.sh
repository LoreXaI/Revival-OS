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
run=("$QEMU" -cpu arm926 -L "$REPLAY/root" -E LD_LIBRARY_PATH=/usr/lib:/lib)
loaded=$("${run[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "$tmp/arm")
grep -F 'libnettle.so.8 => /usr/lib/libnettle.so.8 ' <<< "$loaded"
gcc "${flags[@]}" "$here/trace.c" host.o -l:libnettle.so.8 -o trace
"$CC" "${flags[@]}" "$here/trace.c" arm.o "-L$lib" "-Wl,-rpath-link,$lib:$REPLAY/root/lib" \
    -l:libnettle.so.8 -o trace-arm

if [[ ${CHECK_HOST_AFALG:-0} == 1 ]]; then
    gcc "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie \
        "$here/capacity.c" -l:libnettle.so.8 -o capacity
    ./capacity > "$dst/capacity.csv"
    echo "batch_B,provider,socket,bind,setsockopt,accept4,sendmsg,recvfrom,process_close" > "$dst/syscalls.csv"
fi

census() {
    local backend=$1 kib=$2 expected=$3
    strace -qq -c -e trace=socket,bind,setsockopt,accept4,sendmsg,recvfrom,close \
        -o counts.txt ./trace "$backend" "$kib"
    awk -v mode="$backend" -v batch="$((1024 * kib))" -v ops="$expected" '
        $NF ~ /^(socket|bind|setsockopt|accept4|sendmsg|recvfrom|close)$/ {
            if(NF!=5)exit 1
            n[$NF]=$4
        }
        END {
            split("socket bind setsockopt accept4 sendmsg recvfrom close",names," ")
            printf "%d,%s",batch,mode
            for(i=1;i<=7;i++){
                k=n[names[i]]+0
                if(i<=6 && k!=(i<=3 ? (ops ? 2 : 0) : ops))exit 1
                if(i==7 && k<ops+(ops ? 2 : 0))exit 1
                printf ",%d",k
            }
            print ""
        }' counts.txt >> "$dst/syscalls.csv"
}

sizes=(32 64 96 120 128)
echo 'target,provider,batch_B,known_answers,differentials,declines,aborts,changed_before_cancel_B,discarded_B,peer_verified_B,workspace_B,pair_B' > "$dst/checks.csv"
check_suite() {
    local name=$1
    shift
    if ! "$@" > "$name.csv" 2> check.txt; then
        cat check.txt >&2
        return 1
    fi
    cat check.txt >> "$dst/checks.csv"
}
for kib in "${sizes[@]}"; do
    check_suite "host-$kib" ./host nettle "$kib"
    check_suite "arm-$kib" "${run[@]}" "$tmp/arm" nettle "$kib"
    cmp "arm-$kib.csv" "host-$kib.csv"
    "${run[@]}" "$tmp/trace-arm" nettle "$kib"
    if [[ ${CHECK_HOST_AFALG:-0} == 1 ]]; then
        check_suite "afalg-$kib" ./host host-aesni "$kib"
        diff -u <(cut -d, -f1-15 "host-$kib.csv") <(cut -d, -f1-15 "afalg-$kib.csv")
        ops=$(awk -F, '$2==8388688 { print $4+$5 }' "afalg-$kib.csv")
        census nettle "$kib" 0
        census host-aesni "$kib" "${ops:?missing full READ}"
    else
        ./trace nettle "$kib"
    fi
    echo "PASS $kib KiB, differential and separate linked objects"
done
for name in host arm afalg; do
    [[ -f $name-32.csv ]] || continue
    awk 'NR==1 || FNR>1' "$name"-{32,64,96,120,128}.csv > "$dst/$name.csv"
done
if [[ ${CHECK_HOST_AFALG:-0} == 1 ]]; then
    python3 -B "$here/audit.py" "$dst"
fi
