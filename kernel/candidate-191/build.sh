#!/bin/bash
# Build-only. Requires the exact H3 kernel config and Bootlin toolchain.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
: "${CROSS_COMPILE:?path prefix for Bootlin arm-linux-}"
archive=$(realpath -e "$1")
config=$(realpath -e "$2")
root=$(realpath -m "$3")
case "$4" in H3|trial) ;; *) exit 2;; esac
export ARCH=arm KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026'
export KBUILD_BUILD_HOST=lab KBUILD_BUILD_USER=revival KBUILD_BUILD_VERSION=1 LC_ALL=C
unset KBUILD_OUTPUT LOCALVERSION KCFLAGS
cd "$repo"
pin() { echo "$1  $2" | sha256sum --check --status; }
pin 143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333 "$archive"
pin e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06 "$config"
mkdir "$root" "$root/src" "$root/obj"
export TMPDIR="$root"
tar -xJf "$archive" --strip-components=1 -C "$root/src"
apply_patch() { patch --batch --forward --fuzz=0 -p1 -d "$root/src"; }
while read -r item; do apply_patch < "$item"; done < kernel/patches/6.12/series
mac="$root/src/drivers/net/ethernet/marvell/mv643xx_eth.c"
pin 4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b "$mac"
for id in C1 C2 H1 H2 H3; do
    git show "9f4f3725be36c198c47c5e835ca22c55e9f7131d:tools/rc-int-01/ethernet/patches/$id.patch" | apply_patch
done
pin 1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd "$mac"
if [[ $4 = trial ]]; then
    apply_patch < "$here/0001-ext4-sysfs.patch"
    apply_patch < "$here/0002-napi-rearm.patch"
    pin 8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a "$mac"
fi
cp "$config" "$root/obj/.config"
kbuild() { make -s -C "$root/src" O="$root/obj" -j"${JOBS:-6}" "$@"; }
kbuild olddefconfig
opt=(CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m
    CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m
    CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m)
kbuild zImage modules "${opt[@]}"
cmp "$config" "$root/obj/.config"
kbuild INSTALL_MOD_PATH="$root/modules" INSTALL_MOD_STRIP=1 modules_install
"${CROSS_COMPILE}objcopy" --dump-section ".notes=$root/notes" "$root/obj/vmlinux" "$root/copy.elf"
sha256sum "$mac" "$root/obj/arch/arm/boot/zImage" "$root/notes" "$root/obj/Module.symvers"
