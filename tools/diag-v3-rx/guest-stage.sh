#!/bin/bash
set -euo pipefail
umask 077
sim=$(realpath -e "$1")/tools/kirkwood-sim/asym01
root=$(realpath -m "$2")
src=$(realpath -e "$R/out/lab-results/raid1-opt-01/c/build/linux-6.12.119")
mkdir "$root"
cp -a "$src" "$root/src"
cd "$root/src"
scripts/config -m NFS_FS -m NFS_V3 -m NFSD -d NFSD_V3_ACL -m RPCSEC_GSS_KRB5
make -s olddefconfig
echo '50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0  .config'|sha256sum -c -
for p in "$sim"/rxcopy/guest/RX-{ALIGN,PAGE}.patch "$sim"/convergence/nfs/RX-MISS.patch; do
    patch --fuzz=0 -s --batch --forward -p1 < "$p"
done
