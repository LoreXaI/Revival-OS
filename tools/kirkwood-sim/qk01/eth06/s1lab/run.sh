#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Reconstruct S1 Direct + phase socket reuse from its public inputs.
set -euo pipefail
umask 077
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
fixtures=$(cd "$(dirname "$0")" && pwd)
here=$(cd "$fixtures/.." && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}" "${ROOTFS:?}"
mkdir "$1"
cd "$1"
export TMPDIR="$PWD"
git -C "$repo" archive 8caabe228351774008f58f93c66f67821f08e9f4 \
    buildroot/full-system/samba-s1 tools/smb-s1 | tar xf -
patch -s -p1 --batch --fuzz=0 < "$here/../mem02/samba/direct/s1-direct.patch"
patch -s -p1 --batch --fuzz=0 < "$here/../mem03/socket/both.patch"
sha256sum --check <<'PINS'
e86e49428ae46003c5054bfeca146993f108cfdcf442985b7149d443cacc924f  buildroot/full-system/samba-s1/tx.c
f623a6e64cba7845fc1ee0b91fd2b975a401b5e87c0132c490531b1f340381cf  tools/smb-s1/test.c
PINS
(cd "$HEADERS" && sha256sum --quiet -c "$TMPDIR/tools/smb-s1/headers.sha256")
patch -s -p1 --batch --fuzz=0 < "$fixtures/batches.patch"
sha256sum --check <<'PINS'
be41fbeea39fd04032d08e4e3e7cec90239f12a06e294cd9e3c24181b2c8b3c7  buildroot/full-system/samba-s1/tx.c
3f952c5db7cd289ad392046bbd9499bc090ca02be24bbeabc502c172654b87c7  buildroot/full-system/samba-s1/tx.h
2c700b1f06a8be1047ae4e25bd5c1341daf70ed7730d059875f0eff0f6af3818  tools/smb-s1/test.c
PINS
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$HEADERS" -Ibuildroot/full-system/samba-s1 -Itools/smb-s1 -pthread -Wl,-z,now,-z,relro)
hostflags=(-fsanitize=undefined -fno-sanitize-recover=all -no-pie)
gcc "${flags[@]}" "${hostflags[@]}" "$fixtures/fixture.c" -l:libnettle.so.8 -o host
gcc "${flags[@]}" "${hostflags[@]}" "$fixtures/pressure.c" -Wl,--wrap=sendmsg,--wrap=recv -l:libnettle.so.8 -o pressure
"$CC" "${flags[@]}" "$fixtures/fixture.c" "-L$ROOTFS/usr/lib" \
    "-Wl,-rpath-link,$ROOTFS/usr/lib:$ROOTFS/lib" -l:libnettle.so.8 -o arm
timeout 15 ./pressure >pressure.csv
for test in matrix faults; do
    suffix=
    if [[ "$test" == faults ]]; then suffix=-faults; fi
    timeout 60 ./host host-aesni "$test" >"ops$suffix.csv" 2>"ops$suffix.log"
    timeout 60 ./host nettle "$test" >"host$suffix.csv" 2>"host$suffix.log"
    timeout 180 "$QEMU" -cpu arm926 -L "$ROOTFS" ./arm nettle "$test" >"arm$suffix.csv" 2>"arm$suffix.log"
    cmp "arm$suffix.csv" "host$suffix.csv"
    # ARM Linux ABI, AF_ALG provided by the *host* kernel.
    timeout 180 "$QEMU" -cpu arm926 -L "$ROOTFS" ./arm host-aesni "$test" \
        >"arm-host-afalg$suffix.csv" 2>"arm-host-afalg$suffix.log"
    cmp "arm-host-afalg$suffix.csv" "ops$suffix.csv"
done
sha256sum arm host pressure *.csv buildroot/full-system/samba-s1/tx.{c,h} tools/smb-s1/test.c >SHA256SUMS
python3 -B "$fixtures/check.py" .
