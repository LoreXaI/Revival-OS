#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
: "${RT:?Prepared libtorrent source 0.13.8}"
: "${B:?Cross tool prefix ending in arm-linux-}"
: "${Q:?Path to qemu-arm}"
: "${OUT:?New local output directory}"
here=$PWD
mkdir "$OUT"
cd "$OUT"
cp "$here"/probe.cc "$here"/MC14.patch .
(cd "$RT" && sha256sum -c "$here/sources.txt")
export TMPDIR="$PWD"
CC="${B}g++"
patch --batch --fuzz=0 -o patched.cc "$RT/src/data/chunk.cc" <MC14.patch
cc() {
 "$CC" -DHAVE_CONFIG_H -I"$RT" -I"$RT/src" -I"$RT/src/data" -O2 -D_FORTIFY_SOURCE=1 -g0 -D_LARGEFILE_SOURCE -D_FILE_OFFSET_BITS=64 -DDEBUG -Wall -Wno-deprecated-declarations -fvisibility=hidden -fPIC -DPIC "$@"
}
for obj in data/chunk_part data/memory_chunk torrent/exceptions; do
 cc -c "$RT/src/$obj.cc" -o "${obj#*/}.o"
done
cc -c probe.cc -o probe.o
for variant in ref fix; do
 file="$RT/src/data/chunk.cc"
 set --
 if test "$variant" = fix; then
   file=patched.cc
   set -- fixed
 fi
 cc -c "$file" -o "$variant.o"
 cc -static "$variant.o" probe.o chunk_part.o memory_chunk.o exceptions.o -o "$variant.arm"
 "${B}objdump" -dC "$variant.o" > "$variant.asm"
 "$Q" -cpu arm926 "./$variant.arm" "$@" > "$variant.txt"
 cmp "$variant.txt" "$here/$variant.txt"
done
