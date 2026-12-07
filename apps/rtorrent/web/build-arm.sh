#!/bin/sh
set -eu
export LC_ALL=C

if [ "$#" -ne 5 ]; then
    printf '%s\n' "Usage: $0 BUILT_RTORRENT_SOURCE BUILDROOT_HOST XMLRPC_C_1.60.05_TAR JANSSON_PREFIX NEW_WORKDIR" >&2
    exit 2
fi
project=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
rtorrent_source=$(realpath -- "$1")
host=$(realpath -- "$2")
archive=$(realpath -- "$3")
jansson=$(realpath -- "$4")
mkdir -- "$5"
work=$(realpath -- "$5")
expected=67d860062459ea2784c07b4d7913319d9539fa729f534378e8e41c8918f2adf6
printf '%s  %s\n' "$expected" "$archive" | sha256sum -c -
test -x "$host/bin/arm-linux-gcc"
test -x "$host/bin/arm-linux-g++"
test -x "$rtorrent_source/configure"
build=$("$rtorrent_source/config.guess")
triplet=$("$host/bin/arm-linux-gcc" -dumpmachine)
xmlrpc=$work/arm-xmlrpc
jobs=${JOBS:-4}

mkdir "$work/xmlrpc"
tar -xf "$archive" -C "$work/xmlrpc" --strip-components=1
(
    cd "$work/xmlrpc"
    CC="$host/bin/arm-linux-gcc" CFLAGS='-Os -g0' ./configure \
        --host="$triplet" --build="$build" --prefix="$xmlrpc" \
        --disable-curl-client --disable-libwww-client --disable-abyss-server \
        --disable-cgi-server --disable-abyss-openssl --disable-cplusplus
    make -j"$jobs" CC_FOR_BUILD=cc LD_FOR_BUILD=ld CFLAGS_FOR_BUILD=-O2
    make install CC_FOR_BUILD=cc LD_FOR_BUILD=ld CFLAGS_FOR_BUILD=-O2
) >"$work/build-xmlrpc.log" 2>&1

cp -a -- "$rtorrent_source" "$work/rtorrent-source"
patch -d "$work/rtorrent-source" --fuzz=0 -p1 < "$project/magnet-session-commands.patch"
patch -d "$work/rtorrent-source" --fuzz=0 -p1 < "$project/download-completion-policy.patch"
patch -d "$work/rtorrent-source" --fuzz=0 -p1 < "$project/stable-completion-policy.patch"
patch -d "$work/rtorrent-source" --fuzz=0 -p1 < "$project/magnet-handoff-ownership.patch"
patch -d "$work/rtorrent-source" --fuzz=0 -p1 < "$project/padding-sizes.patch"
(
    cd "$work/rtorrent-source"
    CC="$host/bin/arm-linux-gcc" CFLAGS='-O2 -g0 -D_LARGEFILE_SOURCE -D_FILE_OFFSET_BITS=64' \
    CXX="$host/bin/arm-linux-g++" CXXFLAGS='-O2 -g0 -D_LARGEFILE_SOURCE -D_FILE_OFFSET_BITS=64' \
    PKG_CONFIG="$host/bin/pkg-config" ./configure --target="$triplet" --host="$triplet" \
        --build="$build" --prefix=/usr --sysconfdir=/etc --localstatedir=/var \
        --enable-ipv6 --disable-static --enable-shared --disable-execinfo \
        --with-xmlrpc-c="$xmlrpc/bin/xmlrpc-c-config"
    # Buildroot's previous object files were compiled without XMLRPC.
    make clean
    make -j"$jobs"
    grep -Fx '#define HAVE_XMLRPC_C 1' config.h
) >"$work/build-rtorrent.log" 2>&1

"$project/stage-arm.sh" "$host" "$work/rtorrent-source/src/rtorrent" "$xmlrpc" "$jansson" "$work/stage"
