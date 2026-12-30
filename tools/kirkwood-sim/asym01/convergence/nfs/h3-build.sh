#!/bin/bash
set -euo pipefail
root=$(realpath -e "$1")
here=$(cd "$(dirname "$0")" && pwd)
q="$here/../../rxcopy/guest"
export ARCH=arm KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026'
export KBUILD_BUILD_HOST=lab KBUILD_BUILD_USER=revival KBUILD_BUILD_VERSION=1 LC_ALL=C
unset KBUILD_OUTPUT LOCALVERSION KCFLAGS
for delta in "$q"/RX-{ALIGN,PAGE}.patch "$here"/RX-{MISS,EXT4}.patch; do
    patch --batch --forward --fuzz=0 -p1 -d "$root/src" <"$delta"
done
make -s -C "$root/src" O="$root/obj" -j"${JOBS:-5}" zImage modules \
  CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m \
  CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m \
  CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m
cd "$root/obj"
sha256sum .config vmlinux arch/arm/boot/zImage Module.symvers fs/nfsd/nfsd.ko fs/ext4/ext4.ko net/sunrpc/sunrpc.ko
grep -E 'rxext_get_folio|shmem_rx_register|shmem_rx_withdraw' Module.symvers
