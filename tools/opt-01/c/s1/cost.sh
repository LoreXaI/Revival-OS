#!/bin/bash
set -euo pipefail
export LC_ALL=C
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}"
D=$PWD
export TMPDIR="$PWD/tmp"
for v in REF CTR REG U1 U4 U8;do (
 cd "$v"
 extra=()
 if [[ $v = U* ]];then extra=(../fast.S ../abi.S -DU=${v#U});elif [[ $v = REF ]];then extra=(-DORIGINAL);fi
 flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -Wno-unused-function -fstack-protector-strong -D_FORTIFY_SOURCE=2 -I. -static)
 "$CC" "${flags[@]}" ../probe.c "${extra[@]}" -o bench-arm
 "$CC" "${flags[@]}" -DCOUNT ../probe.c "${extra[@]}" -Wl,--wrap=memcpy -o count-arm
 timeout 45 "$QEMU" -cpu arm926 ./count-arm time >count.csv
 timeout 45 "$QEMU" -cpu arm926 ./bench-arm >layout.csv
 echo "$v";cat count.csv layout.csv
);done
printf 'variant,order,case,lots,blocks,unused,cpu_ns\n' >timing.csv
for i in {1..6};do
 order="REF CTR REG U1 U4 U8"
 if ((i%2==0));then order="U8 U4 U1 REG CTR REF";fi
 for v in $order;do
   printf '%s,%s,' "$v" "$i" >>timing.csv
   timeout 45 "$QEMU" -cpu arm926 "./$v/bench-arm" time >>timing.csv
 done
done
