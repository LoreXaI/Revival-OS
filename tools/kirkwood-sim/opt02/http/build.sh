#!/bin/bash
set -euo pipefail
export TMPDIR=$PWD
D=$PWD
T=lighttpd-1.4.81
if ! test -s "$T.tar.xz"; then
 curl -fLsS --max-time 30 "https://download.lighttpd.net/lighttpd/releases-1.4.x/$T.tar.xz" -o "$T.tar.xz"
fi
echo "d7d42c3fd2fd94b63c915aa7d18f4da3cac5937ddba33e909f81cf50842a5840  $T.tar.xz" |sha256sum -c -
tar xf "$T.tar.xz"
cd "$T"
export PATH="${CC%/*}:$PATH"
test ! -e ../obj || { echo "use a fresh directory" >&2; exit 1; }
fixture() (
 cd ../obj/build
 "$CC" -Os -march=armv5te -marm -mfloat-abi=soft -c ../../fault.c -o fault.o
 sed "s/ -o lighttpd / -Wl,--wrap=sendfile64 fault.o -o ..\/..\/wrapped.$1 /" CMakeFiles/lighttpd.dir/link.txt | sh -e
)
cmake -S . -B ../obj -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=arm -DCMAKE_C_COMPILER="$CC" -DCMAKE_C_FLAGS='-Os -march=armv5te -marm -mfloat-abi=soft' -DCMAKE_INSTALL_PREFIX=/usr -DWITH_PCRE2=OFF -DWITH_ZLIB=OFF -DBUILD_STATIC=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5 >../configure.log 2>&1
cmake --build ../obj --target lighttpd -j2 >../ref.log 2>&1
cp ../obj/build/lighttpd "$D"/light.ref
fixture ref
if test -e ../HTTP-ALIGN.patch; then
 patch -p1 < ../HTTP-ALIGN.patch
 cmake --build ../obj --target lighttpd -j2 >../alt.log 2>&1
 cp ../obj/build/lighttpd "$D"/light.alt
 fixture alt
fi
