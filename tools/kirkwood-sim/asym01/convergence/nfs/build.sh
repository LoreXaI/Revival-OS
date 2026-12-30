#!/bin/bash
# New scratch only. G points at the archived RAID1-OPT-02 guest launcher.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
q="$here/../../rxcopy/guest"
lab=$(realpath -e "${R:?}/out")
tmp=$(realpath -m "$1")
ref=$lab/lab-results/raid1-opt-01/c/build
mkdir "$tmp"
(cd "$ref/linux-6.12.119"; sha256sum --quiet -c ../SHA256SUMS)
test "$(sha256sum "$G/launch.py"|cut -d' ' -f1)" = c3918335477d9c2f48548132616688b0b1e0bbb2e16dd2ce2d8e0626ccf796b0
cp -a "$ref/linux-6.12.119" "$tmp/linux"
cd "$tmp/linux"
export TMPDIR="$tmp"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
scripts/config -m NFS_FS -m NFS_V3 -m NFSD -d NFSD_V3_ACL -m RPCSEC_GSS_KRB5
make -s olddefconfig
echo '50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0  .config' | sha256sum -c -
pack() {
 make -s -j"${JOBS:-5}" zImage modules
 mkdir -p "$tmp/$1"
 cp arch/arm/boot/zImage "$tmp/$1/native"
 cp fs/nfs_common/grace.ko net/sunrpc/sunrpc.ko fs/lockd/lockd.ko fs/nfs/{nfs,nfsv3}.ko fs/nfsd/nfsd.ko "$tmp/$1/"
 (cd "$tmp/$1"; sha256sum ./*.ko native >SHA256SUMS)
}
pack baseline
for delta in "$q"/RX-{ALIGN,PAGE}.patch "$here"/RX-MISS.patch; do
    patch --batch --forward --fuzz=0 -p1 < "$delta"
done
pack miss
patch --batch --forward --fuzz=0 -p1 < "$here/RX-EXT4.patch"
pack guarded
# Fault injection is guest only. Do not mix with the H3 build.
patch --batch --forward --fuzz=0 -p1 < "$here/guest-fault.patch"
pack fault
