#!/bin/bash
set -euo pipefail
export LC_ALL=C
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}"
ROOT="$PWD/root"
export TMPDIR="$PWD/tmp"
for v in REF CTR REG U1 U4 U8;do (
 cd "$v"
 extra=()
 if [[ $v = U* ]];then extra=(../fast.S -DU=${v#U});fi
 "$CC" -std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 -I"$HEADERS" -pthread -Wl,-z,now,-z,relro -I. -I"$1/tools/smb-s1" ../tx49.c "${extra[@]}" -L"$ROOT/usr/lib" -Wl,-rpath-link,"$ROOT/usr/lib:$ROOT/lib" -l:libnettle.so.8 -o tx49-arm
);done
for i in 1 2;do
 order="REF CTR REG U1 U4 U8"
 if ((i==2));then order="U8 U4 U1 REG CTR REF";fi
 for v in $order;do
   timeout 90 "$QEMU" -cpu arm926 -L "$ROOT" "./$v/tx49-arm" >"$v/tx49-$i.csv"
   echo "$v $i $(wc -l < "$v/tx49-$i.csv")"
 done
done
