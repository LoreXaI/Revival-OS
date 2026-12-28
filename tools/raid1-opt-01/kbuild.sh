#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Full independent build in a NEW private directory. No installation on a device.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
tarball=$(realpath -e "$1")
config=$(realpath -e "$2")
root=$(realpath -m "$3")
mkdir "$root"
bash "$repo/kernel/candidate-191/build.sh" "$tarball" "$config" "$root/h3" trial
python3 -B "$here/build.py" "$root/h3/obj" "$root/h3/src" "$root/replay"
export ARCH=arm KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026'
export KBUILD_BUILD_HOST=lab KBUILD_BUILD_USER=revival KBUILD_BUILD_VERSION=1 LC_ALL=C
unset KBUILD_OUTPUT LOCALVERSION KCFLAGS
export TMPDIR="$root"
cd "$root/h3"
cp src/drivers/md/raid1.c ../ref.c
sha256sum obj/{.config,vmlinux,Module.symvers,arch/arm/boot/zImage,drivers/md/md-mod.ko} > ../fixed
restore_source() { cp ../ref.c src/drivers/md/raid1.c; }
trap restore_source EXIT
opt=(CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m
    CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m
    CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m)
for tag in C4 LDMIA BITMAP REF; do
    restore_source
    if [[ $tag != REF ]]; then
        patch --batch --fuzz=0 -p1 -d src < "$here/$tag.patch"
    fi
    make -s -j"${JOBS:-6}" -C src O="$PWD/obj" modules "${opt[@]}"
    cmp obj/drivers/md/raid1.ko ../replay/"$tag"/full.ko
    "${CROSS_COMPILE}strip" --strip-debug obj/drivers/md/raid1.ko -o ../"$tag".ko
    cmp ../"$tag".ko ../replay/"$tag"/raid1.ko
    sha256sum --check --status ../fixed
    sha256sum ../"$tag".ko
done
