#!/bin/bash
set -euo pipefail
tmp=$(realpath "$1")
O=$PWD
test ! -e "$tmp/linux"
test -f pipe/P64.patch
echo "7e3dc148788865b3bd20cfc1883605d26ed9cdba372720f2554f7365429a6e24  $G/build.sh" | sha256sum --quiet -c -
shift
lab=$R/out
source <(sed -n '/^export TMPDIR/,/^export KBUILD_BUILD_USER/p' "$G/build.sh")
mkdir -p "$tmp"
if ! test -d "$tmp/linux";then
(cd "$L" && sha256sum --quiet -c ../SHA256SUMS)
cp -a "$L" "$tmp/linux"
fi
for k in "$@"; do
 case "$k" in p64|d16|dp32|dp64|dp128) ;; *) exit 2;; esac
 mkdir "$k"
 (
 cd "$tmp/linux"
 for f in mm/filemap.c fs/pipe.c fs/splice.c fs/nfsd/vfs.c include/linux/splice.h fs/internal.h;do cp -p "$L/$f" "$f";touch "$f";done
 case "$k" in p*|dp*) sed -e "s/#define REVIVAL_PIPE_SLOTS 64U/#define REVIVAL_PIPE_SLOTS ${k#*p}U/" "$O"/pipe/P64.patch|patch -p1 --fuzz=0;;esac
 case "$k" in d*) patch -p1 --fuzz=0 <"$O"/pipe/DIAG.patch;; esac
 make -s -j4 zImage
 cp arch/arm/boot/zImage "$O/$k/native"
 sha256sum "$O/$k/native"
 )
done
