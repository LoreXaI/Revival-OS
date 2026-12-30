#!/bin/sh
# Build the isolated ARM926 overlay. Never include the fixture layout in p1.
set -eu
: "${UT:?}" "${JA:?}" "${XCC:?}"
src=buildroot/full-system/storage-layout
umask 077
mkdir "$1"
"$XCC" -std=c11 -O2 -Wall -Wextra -Werror -s -DSTORAGE_FDISK -DSTORAGE_STATIC_UTIL \
    -DSTORAGE_QEMU_FIXTURE -I"$UT/libfdisk/src" -I"$UT/libblkid/src" \
    "$src/storage-layout.c" "$UT/.libs/libfdisk.a" "$UT/.libs/libblkid.a" \
    "$UT/.libs/libuuid.a" "$JA/lib/libjansson.a" -lcrypto -o "$1/layout"
"$XCC" -std=c11 -Wall -Wextra -Werror -O2 -s "$src/storage-bbl-meta.c" -lcrypto -o "$1/storage-bbl-meta"
cp "$src/storage-layout-managed" "$1/managed"
