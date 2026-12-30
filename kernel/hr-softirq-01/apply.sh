#!/bin/bash
# Apply only to a fresh trial source, before kernel/candidate-191/build.sh kbuild.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$1"
test ! -e kernel/phy01.c
test ! -e include/linux/phy01.h
test ! -e kernel/hr_decision.h
for p in events cause kick softirq; do
    patch --batch --forward --fuzz=0 -p1 < "$here/$p.patch"
done
cp "$here/phy01.c" kernel/
cp "$here/phy01.h" include/linux/
cp "$here/decision.h" kernel/hr_decision.h
echo 'obj-y += phy01.o' >>kernel/Makefile
