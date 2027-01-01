#!/bin/bash
set -eu
here=$(realpath "$(dirname "$0")")
root=$(realpath "$1")
out=$2
src=$root/src/drivers/md
echo "ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615  $src/raid1.c" | sha256sum -c -
mkdir "$out"
for variant in native next rr; do
    d=$out/$variant
    mkdir "$d"
    cp "$src/raid1.c" "$d"
    case $variant in
        next) patch --fuzz=0 "$d/raid1.c" < "$here/hdd-next.patch";;
        rr) patch --fuzz=0 "$d/raid1.c" < "$here/../../../raid1read/md/RR-LBA.patch";;
    esac
    printf 'obj-m := raid1.o\nccflags-y := -I%s -fmacro-prefix-map=%s=drivers/md -fmacro-prefix-map=%s=drivers/md\n' "$src" "$d" "$src" > "$d/Makefile"
    make -s -C "$root/src" O="$root/obj" M="$d" modules
    "${CROSS_COMPILE}size" "$d/raid1.ko"
    "${CROSS_COMPILE}nm" -u "$d/raid1.ko" > "$d/imports"
    sha256sum "$d/raid1.ko"
done
grep -v -w param_ops_uint "$out/next/imports" | diff -u "$out/native/imports" -
grep -w param_ops_uint "$out/next/imports"
grep -w param_ops_uint "$root/obj/Module.symvers"
