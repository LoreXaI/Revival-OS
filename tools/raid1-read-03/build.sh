#!/bin/bash
# Linux 6.12.119, H3 unchanged except for readahead, no NAS interaction.
set -euo pipefail
umask 077
here=$(dirname "$(realpath -e "$0")")
root=$(realpath -m "$1")
kind=$2
: "${R:?root checkout with private lab}"
. "$R/out/lab-results/hr-softirq-01/a/env"
export TMPDIR=$(dirname "$root") JOBS=${RA_JOBS:-6}
archive=$R/out/kernel-sources/linux-6.12.119.tar.xz
src=$root/src
obj=$root/obj
opts=()
if [[ $kind = guest ]]; then obj=$src; else
    opts=(O="$obj" CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m)
fi
if [[ ${3:-} != rebuild ]]; then
    test ! -e "$root"
    case $kind in
    guest)
        echo "143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333  $archive" | sha256sum -c -
        mkdir "$root" "$src"
        tar -xJf "$archive" --strip-components=1 -C "$src"
        cd "$src"
        for p in "$R"/buildroot/board/ts419/patches/linux/000[89]-*.patch; do
            patch --batch --fuzz=0 -p1 < "$p"
        done
        cp "$L/sim-08/config-arm926" .config
        scripts/config -m MD_RAID1 --disable LOCALVERSION_AUTO --set-str LOCALVERSION "-opt01"
        scripts/config -m NFS_FS -m NFS_V3 -m NFSD -d NFSD_V3_ACL -m RPCSEC_GSS_KRB5
        make -s olddefconfig
        echo '50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0  .config'|sha256sum -c -
        ;;
    target|replica)
        recipe=$here/../../kernel/candidate-191/build.sh
        echo "eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856  $recipe" | sha256sum -c -
        bash -c "$(sed '/^opt=(/,$d' "$recipe")" "$recipe" "$archive" "$CFG" "$root" trial
        cmp "$CFG" "$obj/.config" ;;
    *) exit 2 ;;
    esac
    cp "$src/mm/readahead.c" "$root/original.c"
fi
if [[ ${3:-} != base ]]; then
    python3 -B "$here/apply.py" "$root"
fi
if [[ $kind = guest ]]; then
    export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC' KBUILD_BUILD_HOST=build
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
