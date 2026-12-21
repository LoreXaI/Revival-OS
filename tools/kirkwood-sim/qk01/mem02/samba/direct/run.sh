#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
rev=8caabe228351774008f58f93c66f67821f08e9f4
[[ $# == 1 && $1 == /* && $HEADERS == /* ]]
mkdir -- "$1"
cd "$1"
export TMPDIR="$PWD"
mkdir orig
git -C "$repo" archive "$rev" buildroot/full-system/samba-s1 tools/smb-s1 | tar -C orig -xf -
(cd "$HEADERS" && sha256sum --quiet -c "$TMPDIR/orig/tools/smb-s1/headers.sha256")
cp -a orig trial
patch -p1 --batch --fuzz=0 -d trial < "$here/s1-direct.patch"
for f in tx.h bridge.c format.h exports.map; do
    cmp {orig,trial}/buildroot/full-system/samba-s1/"$f"
done
if cmp -s {orig,trial}/buildroot/full-system/samba-s1/tx.c; then exit 1; fi
if [[ -n ${HISTORICAL:-} ]]; then
    [[ $HISTORICAL == /* ]]
    python3 -B trial/tools/smb-s1/check.py "$HISTORICAL"
    if python3 -B trial/tools/smb-s1/check.py "$HISTORICAL" --direct 2>negative.log; then
        exit 1
    fi
    grep -Fq 'batch accounting' negative.log
fi
for d in orig trial; do
    (cd "$d"
     src=$PWD/buildroot/full-system/samba-s1
     tests=$PWD/tools/smb-s1
     flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2
            -I"$HEADERS" -I"$src" -I"$tests" -pthread -Wl,-z,now,-z,relro)
     gcc "${flags[@]}" -fPIC -c "$src/tx.c" -o tx.o
     nm -g --defined-only tx.o | awk '{print $2,$3}' >public.txt
     flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all -no-pie)
     gcc "${flags[@]}" "$tests/test.c" -l:libnettle.so.8 -o host
     timeout 30 ./host nettle >host.csv 2>checks.csv
     timeout 30 ./host host-aesni >host-afalg.csv 2>>checks.csv
     timeout 30 ./host accept-errors >accept-errors.csv
     direct=0
     if [[ $d == trial ]]; then direct=1; fi
     gcc "${flags[@]}" -DTRIAL=$direct "$here/probe.c" -Wl,--wrap=sendmsg,--wrap=recv \
         -l:libnettle.so.8 -o probe
     timeout 30 ./probe >probe.csv)
done
for f in checks.csv accept-errors.csv public.txt; do cmp {orig,trial}/"$f"; done
python3 -B "$here/compare.py"
patch -R -p1 --batch --fuzz=0 -d trial < "$here/s1-direct.patch"
diff -qr {orig,trial}/buildroot
diff -qr {orig,trial}/tools
echo 'PASS reverse patch, original sources restored'
