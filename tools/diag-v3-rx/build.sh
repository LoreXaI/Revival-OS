#!/bin/bash
set -euo pipefail
root=$(realpath -e "$1")
here=$(dirname "$(realpath -e "$0")")
. "$here/env.sh"
opts=()
if test "$2" = guest; then
    export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC' KBUILD_BUILD_HOST=build
    obj="$root/src"
else
    obj="$root/obj"
    opts=(O="$obj" CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m)
fi
make -s -C "$root/src" -j"$JOBS" "${opts[@]}" zImage modules
if test "$2" = guest; then
    cd "$obj"
    cp arch/arm/boot/zImage "$root/native"
    cp fs/nfs_common/grace.ko net/sunrpc/sunrpc.ko fs/lockd/lockd.ko fs/nfs/{nfs,nfsv3}.ko fs/nfsd/nfsd.ko "$root/"
else
    cmp "$CFG" "$obj/.config"
    make -s -C "$root/src" O="$obj" INSTALL_MOD_PATH="$root/modules" INSTALL_MOD_STRIP=1 modules_install
fi
cd "$obj"
"${CROSS_COMPILE}objcopy" --dump-section ".notes=$root/notes" vmlinux "$root/copy.elf"
sha256sum .config vmlinux Module.symvers arch/arm/boot/zImage fs/nfsd/nfsd.ko net/sunrpc/sunrpc.ko
