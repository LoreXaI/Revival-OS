#!/bin/bash
set -euo pipefail
export LC_ALL=C
: "${CC:?}" "${HEADERS:?}" "${ROOT:?}"
here=$(cd "$(dirname "$0")" && pwd)
repo=$1
src=$repo/buildroot/full-system/samba-s1
s=$repo/tools/opt-01/c/s1
(cd "$s"; sha256sum -c --quiet SHA256SUMS)
(cd "$HEADERS"; sha256sum -c --quiet "$repo/tools/smb-s1/headers.sha256")
mkdir "$2"
cd "$2"
python3 -B "$s/variants.py" "$src"
cmp CTR/format.patch "$s/../S1-CTR.patch"
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2 -I"$HEADERS" -pthread -ffunction-sections -fdata-sections)
for v in REF CTR U4 U8; do
    f=("${flags[@]}" -I"$v" -I"$s" -Dfill=fill_$v -Dabi_check=abi_$v -Dtx_read=tx_$v -Dtx_cancel=cancel_$v)
    if [[ $v == U* ]]; then
        f+=(-DU=${v#U})
        "$CC" "${f[@]}" -c "$s/fast.S" -o "$v-fast.o"
        "$CC" "${f[@]}" -c "$s/abi.S" -o "$v-abi.o"
    fi
    "$CC" "${f[@]}" -Wno-unused-function -Dunused_probe_main=unused_$v -DRAM=ram_$v -DCHECK_LAYOUT=check_$v -c "$here/prepare.c" -o "$v-ram.o"
    "$CC" "${f[@]}" -fPIC -c "$v/tx.c" -o "$v-tx.o"
    "$CC" "${f[@]}" -fPIC -DOFFLINE_CHECKS -c "$v/tx.c" -o "$v-dry.o"
done
for mode in tx dry;do
    opt=()
    if [[ $mode == dry ]];then opt=(-DOFFLINE_CHECKS);fi
    "$CC" "${flags[@]}" "${opt[@]}" -IREF "$here/bench.c" *-"$mode".o *-ram.o *-fast.o *-abi.o \
        -Wl,--gc-sections,-z,now,-z,relro -L"$ROOT/usr/lib" -Wl,-rpath-link,"$ROOT/usr/lib:$ROOT/lib" -l:libnettle.so.8 -o "$mode.elf"
    "${CC%gcc}objdump" -d "$mode.elf" >"$mode.asm"
    "${CC%gcc}strip" -o "$mode.arm" "$mode.elf"
    "${CC%gcc}readelf" -A -d -l "$mode.arm" >"$mode.info"
    sha256sum "$mode.arm"
done
(cd "$ROOT";sha256sum lib/ld-linux.so.3 lib/libc.so.6 usr/lib/libnettle.so.8) > deps.sha256
