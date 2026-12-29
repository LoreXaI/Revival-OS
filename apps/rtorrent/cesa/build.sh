#!/bin/sh
set -eu
umask 077

if [ "$#" -ne 5 ]; then
    printf 'Usage: %s BUILT_LIBTORRENT_0.13.8 NEW_OUTPUT {hardware|fixture|hardware-direct|fixture-direct} PATCHELF ARM_STRIP\n' "$0" >&2
    exit 2
fi
source_dir=$(realpath -e -- "$1")
output=$(realpath -m -- "$2")
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
case "$3" in
    hardware|fixture) variant=$3; direct=0 ;;
    hardware-direct|fixture-direct) variant=${3%-direct}; direct=1 ;;
    *) exit 2 ;;
esac
patchelf=$(realpath -e -- "$4")
arm_strip=$(realpath -e -- "$5")
test -x "$patchelf" && test -x "$arm_strip"
test ! -e "$output" && test ! -L "$output"
(
    cd "$source_dir"
    sha256sum -c <<'EOF'
7680a3ac99fb5650bf215b17e35c61fb798c5b94fefbde7792a8f10af4657685  src/data/hash_check_queue.cc
24d1cfdac2c9982de5ada2f0d45033d84cdee2352463eae51015c316a9a15bab  config.h
172b15455b8faad5b34a5ac9b28b88730d01574998aaef6d73332a58f970a74a  src/.libs/libtorrent.so.21.0.0
EOF
)
mkdir "$output"
cp -a --reflink=auto "$source_dir" "$output/source"
tree=$output/source
patch -d "$tree" -p1 < "$here/queue.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/padding.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/magnet-uri.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/magnet-buffered-bitfield.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/magnet-batch.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/magnet-mse.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/block-transfer-reclaim.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/hash-queue-cancel.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/block-failed-budget.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/cesa-confirm-unexpected-digest.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/read-only-hash-check.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/padding-requests.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/created-files.patch"
patch -d "$tree" --fuzz=0 -p1 < "$here/chunk-preload.patch"
cp -- "$here/created-files.h" "$tree/src/torrent/data/"
# Both variants modify internal headers. The pinned checkout disables dependency tracking.
make -C "$tree/src" clean > "$output/clean.log" 2>&1
cp -- "$here/revival-cesa-piece.h" "$tree/src/data/"
cp -- "$here/revival-cesa-sha1-stream.h" "$tree/src/data/"
cp -- "$here/$variant-transport.h" "$tree/src/data/revival-cesa-transport.h"
cp -- "$here/../../../cesa/src/af-alg-sha1.h" "$tree/src/data/revival-af-alg-sha1.h"
if [ "$direct" -eq 1 ]; then
    patch -d "$tree" --fuzz=0 -p1 < "$here/sha1-direct.patch"
fi

make -C "$tree/src" -j"${JOBS:-1}" V=1 > "$output/build.log" 2>&1
cp -- "$tree/src/.libs/libtorrent.so.21.0.0" "$output/libtorrent.so.21.0.0"
"$patchelf" --remove-rpath "$output/libtorrent.so.21.0.0"
"$arm_strip" --strip-unneeded "$output/libtorrent.so.21.0.0"
ln -s libtorrent.so.21.0.0 "$output/libtorrent.so.21"
readelf -h -A -d "$output/libtorrent.so.21.0.0" > "$output/elf.txt"
exports() {
    readelf --dyn-syms --wide "$1" | awk 'NF >= 8 && $7 != "UND" && $1 ~ /^[0-9]+:$/ { print $4, $5, $6, $8 }' | LC_ALL=C sort
}
needed() {
    readelf -d "$1" | awk '/\(SONAME\)|\(NEEDED\)/ {print $2, $NF}'
}
exports "$source_dir/src/.libs/libtorrent.so.21.0.0" > "$output/exports.reference"
exports "$output/libtorrent.so.21.0.0" > "$output/exports.candidate"
needed "$source_dir/src/.libs/libtorrent.so.21.0.0" > "$output/needed.reference"
needed "$output/libtorrent.so.21.0.0" > "$output/needed.candidate"
cmp "$output/exports.reference" "$output/exports.candidate"
cmp "$output/needed.reference" "$output/needed.candidate"
if grep -Eq '\((RPATH|RUNPATH)\)' "$output/elf.txt"; then exit 1; fi
if [ "$variant" = hardware ]; then
    grep -aFq 'mv-sha1' "$output/libtorrent.so.21.0.0"
    if grep -aEq 'REVIVAL_TEST_CESA_FAULT|sha1-lib' "$output/libtorrent.so.21.0.0"; then exit 1; fi
else
    grep -aFq 'REVIVAL_TEST_CESA_FAULT' "$output/libtorrent.so.21.0.0"
fi
(
    cd "$output"
    sha256sum libtorrent.so.21.0.0 > SHA256SUMS
    cat SHA256SUMS
)
