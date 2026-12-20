#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build an observer for B's isolated lab listener. No install or live operation.
set -euo pipefail
test "$#" = 3
: "${HEADERS:?target headers}" "${CC:?target compiler}"
here=$(dirname "$(realpath "$0")")
src=$(realpath -e "$1/buildroot/full-system/samba-s1")
root=$(realpath -e "$2")
out=$(realpath -m "$3")
mkdir -m 700 "$out"
cd "$out"
cp "$src"/{tx.c,tx.h,bridge.c,format.h,abi.h,exports.map} .
sha256sum -c "$here/source.sha256"
lib=$root/usr/lib
build() {
    "$CC" -std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong \
        -D_FORTIFY_SOURCE=2 -fPIC -pthread -shared -Wl,-z,now,-z,relro,-z,defs \
        -Wl,--version-script=exports.map -I"$HEADERS" bridge.c tx.c \
        -L"$lib/revival/samba-cesa" -L"$lib" "-Wl,-rpath-link,$lib:$root/lib" \
        -l:libgnutls.so.30 -l:libnettle.so.8 -ldl -s -o "$1"
}
build tx.so
mv tx.so stock.so
echo '8e979efb867a6430eae6d8446d8d56a198b241b48f587e336779e18721b49bbb  stock.so' | sha256sum -c -
patch -p1 --fuzz=0 < "$here/residues.patch"
sed -i "s|/run/revival-smb/s1.csv|/run/revival-mem02-observe/s1.csv|" bridge.c
build tx.so
sha256sum tx.so
