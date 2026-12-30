#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
: "${CC:?set CC to absolute cross gcc}" "${O:?set O to H3/96 obj tree}"
out=${1:?new output directory}
mkdir "$out"
p=${CC%gcc}
obj="$O/arch/arm/lib/memcpy.o"
printf '%s  %s\n' 1a248047f333c8a2727b9d7787388e6a5e3a6e0bc16d0193c4f45990095b78a7 "$obj" |sha256sum -c -
"${p}objcopy" -O binary -j .text "$obj" "$out/text.bin"
printf '%s  %s\n' 3d04ae24c53fe42b5ce257413de40b62db6c205680f47bb34ad22ea10d940834 "$out/text.bin" |sha256sum -c -
"${p}objcopy" --set-section-alignment .text=32 --redefine-sym __memcpy=rx_memcpy --strip-symbol mmiocpy --strip-symbol memcpy "$obj" "$out/copy.o"
"${p}objdump" -d "$out/copy.o" > "$out/copy.dis"
flags="-std=c11 -O2 -Wall -Wextra -Werror -fno-builtin-memcpy -fstack-protector-strong -D_FORTIFY_SOURCE=2"
gcc $flags rxcopy.c -o "$out/host"
"$CC" $flags -marm -march=armv5te -DKERNEL_ARM -static -Wl,-z,noexecstack rxcopy.c "$out/copy.o" -o "$out/arm"
gcc $flags -DNEGATIVE_CONTROL rxcopy.c -o "$out/negative"
if "$out/negative" > "$out/negative.log" 2>&1; then exit 1; else test "$?" -eq 2; fi
grep '^VETO ' "$out/negative.log"
for obj in "$O/vmlinux" "$out/arm"; do
    sym=rx_memcpy
    if [ "$obj" = "$O/vmlinux" ]; then sym=__memcpy; fi
    "${p}objdump" -h "$obj" > "$out/sections"
    "${p}nm" -S "$obj" > "$out/symbols"
    python3 - "$obj" "$out" "$sym" <<'PYVERIFY'
import sys
from pathlib import Path
fname,folder,symbol=sys.argv[1:]
out=Path(folder)
elf=Path(fname).read_bytes()
code=(out/'text.bin').read_bytes()
addr,size,kind,name=next(row.split() for row in (out/'symbols').read_text().splitlines() if row.endswith(' '+symbol))
section=next(row.split() for row in (out/'sections').read_text().splitlines() if ' .text ' in row)
pos=int(addr,16)-int(section[3],16)+int(section[5],16)
if kind!='T' or int(addr,16)%32 or int(size,16)!=932 or elf[pos:pos+932]!=code:
    raise SystemExit("copy bytes mismatch")
print(name, addr, size)
PYVERIFY
done
"${p}objdump" -d "$out/arm" |grep -E 'bl\s+[[:xdigit:]]+ <rx_memcpy>'
sha256sum "$out/arm" "$out/host"
"$out/host" > "$out/host.txt"
"${QEMU:?set QEMU to qemu-arm}" -cpu arm926 "$out/arm" > "$out/arm.txt"
python3 -B reduce.py "$out" > "$out/summary.json"
