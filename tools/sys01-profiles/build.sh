#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Fresh output, pinned P0 sysroot. No installation or target transport.
set -euo pipefail
umask 077
: "${ARMCC:?}" "${ARMJSON:?}" "${DEV_INCLUDE:?}" "${OPENSSL_INCLUDE:?}" "${ARM_ROOT:?}"
dest=${1:?new output directory}
mkdir "$dest" "$dest/inc"
ln -s "$OPENSSL_INCLUDE/openssl" "$dest/inc/openssl"
root=$(cd "$(dirname "$0")/../.." && pwd)
lib=$ARM_ROOT/usr/lib
pkg=$root/buildroot/package/revival-lan-observer
base=(-Wall -Wextra -Werror -s -I"$ARMJSON/include")
crypto=(-I"$dest/inc" -I"$OPENSSL_INCLUDE/arm-linux-gnueabi")
apps=(-Os "${base[@]}" -I"$DEV_INCLUDE" -Wl,-rpath-link,"$lib" -Wl,-rpath-link,"$ARM_ROOT/lib")
json="$ARMJSON/lib/libjansson.a"
"$ARMCC" -std=c11 "${apps[@]}" -I"$DEV_INCLUDE/x86_64-linux-gnu" "${crypto[@]}" \
    "$pkg/amule-gateway.c" "$json" "$lib/libcurl.so.4" "$lib/libcrypto.so.3" -o "$dest/amule-gateway.cgi"
"${ARMCC%gcc}g++" -std=c++17 "${apps[@]}" "$root/apps/rtorrent/web/revival-torrents.cpp" \
    "$lib/libxmlrpc.so.3" "$lib/libxmlrpc_util.so.4" "$lib/libtorrent.so.21" "$json" -o "$dest/revival-torrents"
"$ARMCC" -std=c11 -O2 "${base[@]}" "$root/buildroot/full-system/storage-protection/storage-protection.c" \
    "$json" -o "$dest/storage-protection"
"$ARMCC" -std=c11 -O2 -Wall -Wextra -Werror -s "${crypto[@]}" -DWEB_WATCH_EVENTS \
    "$pkg/web-watch.c" "$lib/libcrypto.so.3" -o "$dest/web-watch"
