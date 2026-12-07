#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    printf 'Usage: %s AMULE_3_2_0_SOURCE\n' "$0" >&2
    exit 2
fi
source=$(realpath -e -- "$1")
project=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
revision=0db738ed62ae660de2970db494976ca592bd878b
if [ -e "$source/.git" ]; then
    test "$(git -C "$source" rev-parse HEAD)" = "$revision"
else
    grep -Fxq "node: $revision" "$source/.git_archival.txt"
fi

for name in preallocation completion log-retention aich-direct; do
    patch --batch --forward --fuzz=0 --directory="$source" -p1 < "$project/patches/$name.patch"
done
install -m 0644 "$project/aich-leaf.h" "$source/src/RevivalAichLeaf.h"
install -m 0644 "$project/../rtorrent/cesa/hardware-transport.h" "$source/src/revival-cesa-transport.h"
install -m 0644 "$project/../../cesa/src/af-alg-sha1.h" "$source/src/revival-af-alg-sha1.h"
