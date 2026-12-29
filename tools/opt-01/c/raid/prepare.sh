#!/bin/bash
set -euo pipefail
test -n "$R"
test -n "$G"
test ! -e linux
frozen=$R/out/lab-results/raid1-opt-01/c/build/linux-6.12.119
(cd "$frozen";sha256sum --quiet -c ../SHA256SUMS)
cp -a "$frozen" linux
for patchfile in "$R"/buildroot/board/ts419/patches/linux/001{0,1}-*; do
    (cd linux;patch --fuzz=0 -p1 < "$patchfile")
done
cmp linux/drivers/md/raid1.c "$R/out/lab-results/raid1-opt-02/c/U.c"
mkdir original
cp linux/drivers/md/{md.c,raid1.c,raid1.h} original/
sha256sum -c sources.txt
python3 -B probe.py
bash make.sh probe
bash variants.sh
bash alloc.sh
python3 -B guest.py p1:probe:smoke:2
bash performance.sh
bash guards.sh
python3 -B guest.py ar:slab-ref:smoke:2 ao:slab-obj:smoke:2 ab:slab-cache:smoke:2
python3 -B replay.py --extract > reproduced.json
