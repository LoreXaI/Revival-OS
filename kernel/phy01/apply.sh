#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$1"
test ! -e kernel/phy01.c
for s in 12 34 5 67; do
    patch --batch --fuzz=0 --forward -p1 < "$here/s$s.patch"
done
cp "$here/phy01.c" kernel/
cp "$here/phy01.h" include/linux/
echo 'obj-y += phy01.o' >>kernel/Makefile
