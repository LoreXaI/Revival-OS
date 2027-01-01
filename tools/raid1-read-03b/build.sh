#!/bin/bash
# New O= trees. The reference source and objects are read-only inputs.
set -euo pipefail
umask 077
here=$(dirname "$(realpath -e "$0")")
root=$(realpath -m "$1")
kind=$2
ref=$3
. "$R/out/lab-results/hr-softirq-01/a/env"
export TMPDIR=$(dirname "$root") JOBS=${RA_JOBS:-8}
src=$root/src
obj=$root/obj
opts=(O="$obj")
if [[ $kind = guest ]]; then
    export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC' KBUILD_BUILD_HOST=build
    config=$ref
    echo "50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0  $config" | sha256sum -c -
else
    config=$CFG
    opts=(O="$obj" CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m)
fi
if [[ ! -e "$root" ]]; then
    mkdir -p "$obj"
    ln -s "$SOURCE" "$src"
    cp "$SOURCE/../original."{c,h} "$root"
    cp "$config" "$obj/.config"
fi
make -s -C "$src" -j"$JOBS" "${opts[@]}" zImage modules
if [[ $kind = guest ]]; then
    cd "$obj"
    cp arch/arm/boot/zImage "$root/native"
    cp fs/nfs_common/grace.ko net/sunrpc/sunrpc.ko fs/lockd/lockd.ko fs/nfs/{nfs,nfsv3}.ko fs/nfsd/nfsd.ko "$root/"
else
    cmp "$CFG" "$obj/.config"
    make -s -C "$src" O="$obj" INSTALL_MOD_PATH="$root/modules" INSTALL_MOD_STRIP=1 modules_install
fi
cd "$obj"
"${CROSS_COMPILE}objcopy" --dump-section ".notes=$root/notes" vmlinux "$root/copy.elf"
sha256sum .config vmlinux Module.symvers arch/arm/boot/zImage fs/nfsd/nfsd.ko net/sunrpc/sunrpc.ko mm/readahead.o
rm "$root/copy.elf"
