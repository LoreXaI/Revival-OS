#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
    printf 'Usage: %s NEW_WORK_DIRECTORY REVIVAL_RTORRENT_SDK\n' "$0" >&2
    exit 2
fi

script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
sdk=$(realpath -e -- "$2")
mkdir -- "$1"
work=$(realpath -e -- "$1")
cross=$sdk/bin/arm-linux-
host=$("$cross"g++ -dumpmachine)
test "$host" = arm-buildroot-linux-gnueabi
sysroot=$("$cross"g++ -print-sysroot)
test -r "$sysroot/usr/include/curl/curl.h"
test -r "$sysroot/usr/lib/libcurl.so.4"
test -r "$sysroot/usr/lib/libz.so.1"
deps=$work/deps
boost=$work/boost-headers
jobs=$(nproc)
if [ "$jobs" -gt 8 ]; then jobs=8; fi
export LC_ALL=C SOURCE_DATE_EPOCH=1793188129
umask 022

fetch() {
    archive=$work/sources/$1
    curl --fail --silent --show-error --location --retry 2 -o "$archive" "$2"
    printf '%s  %s\n' "$3" "$archive" | sha256sum --check
    tar -xf "$archive" -C "$work"
}

mkdir "$work/sources"
fetch amule-3.2.0.tar.gz https://codeload.github.com/amule-org/amule/tar.gz/refs/tags/3.2.0 \
    0be8014d7db4c28240167820855095041dd9826a360a6174b4a0bc4b040ce7a1
"$script_dir/apply-native-patches.sh" "$work/amule-3.2.0"
fetch wxWidgets-3.2.12.tar.bz2 https://github.com/wxWidgets/wxWidgets/releases/download/v3.2.12/wxWidgets-3.2.12.tar.bz2 \
    a62719bb5e1dcc41c1a6fc1eecd499c7ee8521f70402c7b1bb3342a1e16344e0
fetch cryptopp-8.9.0.tar.gz https://codeload.github.com/weidai11/cryptopp/tar.gz/refs/tags/CRYPTOPP_8_9_0 \
    ab5174b9b5c6236588e15a1aa1aaecb6658cdbe09501c7981ac8db276a24d9ab
fetch boost_1_89_0.tar.bz2 https://archives.boost.io/release/1.89.0/source/boost_1_89_0.tar.bz2 \
    85a33fa22621b4f314f8e85e1a5e2a9363d22e4f4992925d4bb3bc631b5a0c7a

mkdir "$work/wx-out"
(
    cd "$work/wx-out"
    CC="$cross"gcc CXX="$cross"g++ AR="$cross"ar RANLIB="$cross"ranlib STRIP="$cross"strip \
    CPPFLAGS="-I$sysroot/usr/include" CFLAGS='-Os -fPIC' CXXFLAGS='-Os -fPIC' \
    LDFLAGS="-Wl,-rpath-link,$sysroot/usr/lib" \
    PKG_CONFIG="$sdk/bin/pkg-config" PKG_CONFIG_LIBDIR="$sysroot/usr/lib/pkgconfig" \
    PKG_CONFIG_SYSROOT_DIR="$sysroot" \
    "$work/wxWidgets-3.2.12/configure" --build="$(gcc -dumpmachine)" --host="$host" \
        --prefix="$deps" --disable-gui --disable-debug --disable-precomp-headers \
        --without-subdirs --without-expat --with-regex=builtin --with-zlib=sys \
        --with-libcurl --disable-mimetype --disable-secretstore --disable-debugreport \
        --disable-fs_inet --disable-ftp --disable-sound --without-libjbig --without-liblzma \
        --disable-sys-libs
    make -j"$jobs"
    make install
) >"$work/wx.log" 2>&1
printf '%s\n' 'Built wxBase and wxNet'

(
    cd "$work/cryptopp-CRYPTOPP_8_9_0"
    make -j"$jobs" CXX="$cross"g++ AR="$cross"ar RANLIB="$cross"ranlib \
        'CXXFLAGS=-Os -fPIC -DCRYPTOPP_DISABLE_ARM_NEON -DCRYPTOPP_DISABLE_ALTIVEC -DNDEBUG' \
        PREFIX="$deps" shared libcryptopp.pc
    make CXX="$cross"g++ AR="$cross"ar RANLIB="$cross"ranlib \
        PREFIX="$deps" LDCONFIG=/bin/true install-lib
) >"$work/cryptopp.log" 2>&1
printf '%s\n' 'Built Crypto++'

(
    cd "$work/boost_1_89_0"
    ./bootstrap.sh --with-libraries=headers
    ./b2 -j"$jobs" --with-headers --prefix="$boost" install
) >"$work/boost.log" 2>&1
printf '%s\n' 'Installed Boost headers'

"$script_dir/compile-engine-armv5.sh" "$work" "$sdk" "$jobs"
"$script_dir/build-stage-armv5.sh" "$work" "$sdk" "$work/payload"
printf 'ARMv5 payload in %s/payload\n' "$work"
