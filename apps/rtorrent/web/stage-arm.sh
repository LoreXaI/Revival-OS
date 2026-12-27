#!/bin/sh
set -eu
export LC_ALL=C

if [ "$#" -ne 5 ]; then
    printf '%s\n' "Usage: $0 BUILDROOT_HOST RTORRENT_BINARY XMLRPC_PREFIX JANSSON_PREFIX NEW_STAGE" >&2
    exit 2
fi
project=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
host=$(realpath -- "$1")
rtorrent=$(realpath -- "$2")
xmlrpc=$(realpath -- "$3")
jansson=$(realpath -- "$4")
stage=$5
[ ! -e "$stage" ]
readelf -d "$rtorrent" | grep -Fq '[libxmlrpc_server.so.3]'
mkdir -p "$stage/root/usr/bin" "$stage/root/usr/sbin" "$stage/root/usr/lib"

install -m 0755 "$rtorrent" "$stage/root/usr/bin/rtorrent"
"$host/bin/arm-linux-g++" -std=c++17 -Os -s -Wall -Wextra -Werror \
    -I"$xmlrpc/include" -I"$jansson/include" "$project/revival-torrents.cpp" \
    -L"$xmlrpc/lib" -Wl,-rpath-link,"$xmlrpc/lib" -lxmlrpc -lxmlrpc_util -ltorrent \
    "$jansson/lib/libjansson.a" -o "$stage/root/usr/sbin/revival-torrents"
chmod 0755 "$stage/root/usr/sbin/revival-torrents"
for library in libxmlrpc.so.3 libxmlrpc_server.so.3 libxmlrpc_xmlparse.so.3 libxmlrpc_xmltok.so.3 libxmlrpc_util.so.4; do
    install -m 0755 "$xmlrpc/lib/$library" "$stage/root/usr/lib/$library"
done

(
    cd "$stage/root"
    for file in usr/bin/rtorrent usr/sbin/revival-torrents usr/lib/libxmlrpc*; do
        # The bridge is already stripped by the linker. Running objcopy
        # again rewrites its ELF OSABI byte with the armel toolchain.
        if [ "$file" != usr/sbin/revival-torrents ]; then
            "$host/bin/arm-linux-strip" --strip-unneeded "$file"
        fi
        readelf -h "$file" | grep -Eq 'Machine: *ARM$'
        if readelf -d "$file" | grep -Eq '\((RPATH|RUNPATH)\)'; then
            "${PATCHELF:-patchelf}" --remove-rpath "$file"
            if readelf -d "$file" | grep -Eq '\((RPATH|RUNPATH)\)'; then
                printf '%s\n' "Unexpected library search path in $file" >&2
                exit 1
            fi
        fi
        sha256sum -- "$file"
    done
) >"$stage/manifest.sha256"
stage_dir=$(realpath -e -- "$stage")
# Bind this particular bridge to the storage admission API it was built with.
(
    cd "$project/../../.."
    sha256sum apps/rtorrent/web/revival-torrents.cpp apps/rtorrent/cesa/created-files.h buildroot/full-system/storage-protection/admission.h
    cd "$stage_dir/root"
    sha256sum usr/sbin/revival-torrents
) >"$stage/bridge.sha256"
du -sk "$stage/root"
