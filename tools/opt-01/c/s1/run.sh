#!/bin/bash
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_S1_TRACE ABI_FIXTURE
R=$1
D=$PWD
ROOT=$PWD/root
TEST="$R/tools/smb-s1"
SRC="$R/buildroot/full-system/samba-s1"
mkdir -p tmp
export TMPDIR="$PWD/tmp"
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}"
(cd "$HEADERS";sha256sum --quiet -c "$TEST/headers.sha256")
python3 -B variants.py "$SRC"
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 -I"$HEADERS" -pthread -Wl,-z,now,-z,relro)
for v in REF CTR REG U1 U4 U8;do (
 cd "$v"
 extra=()
 if [[ $v = U* ]];then extra=(../fast.S -DU=${v#U});fi
 "$CC" "${flags[@]}" -fPIC -shared -Wl,-z,defs -Wl,--version-script=exports.map bridge.c tx.c "${extra[@]}" -L"$ROOT/usr/lib/revival/samba-cesa" -L"$ROOT/usr/lib" -Wl,-rpath-link,"$ROOT/usr/lib:$ROOT/lib" -l:libgnutls.so.30 -l:libnettle.so.8 -ldl -s -o tx.so
 if [[ $v = REF ]];then cmp tx.so "$ROOT/usr/lib/revival/samba-s1/tx.so";fi
 "${CC%gcc}objdump" -d tx.so > tx.asm
 "${CC%gcc}readelf" -W -s tx.so |awk '$5=="GLOBAL" && $7!="UND"{print $4,$5,$6,$8}'|sort > exports.txt
 cmp ../REF/exports.txt exports.txt
 "${CC%gcc}size" tx.so
 "$CC" "${flags[@]}" -I. "$TEST/test.c" "${extra[@]}" -L"$ROOT/usr/lib" -Wl,-rpath-link,"$ROOT/usr/lib:$ROOT/lib" -l:libnettle.so.8 -o test-arm
 "$CC" "${flags[@]}" -fPIC -c tx.c -o tx.o
 "${CC%gcc}objdump" -dr tx.o > tx.o.asm
 "$CC" "${flags[@]}" -fPIC -fno-inline -c tx.c -o noinline.o
 "${CC%gcc}objdump" -dr noinline.o > noinline.asm
 sha256sum tx.so
) ;done
for v in REF CTR REG U1 U4 U8;do (
 cd "$v"
 timeout 90 "$QEMU" -cpu arm926 -L "$ROOT" ./test-arm nettle > check.csv 2> check.log
 cmp ../REF/check.csv check.csv
 cmp ../REF/check.log check.log
 echo "$v";cat check.log;sha256sum check.csv
);done
