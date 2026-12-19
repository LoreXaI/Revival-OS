#!/bin/bash
# Called by kit/build-kernel.sh with the verified and patched Linux tree.
set -euo pipefail
umask 077
src=$1 host=$2 config=$3 modules=$4 build=$5
release=$(basename -- "$modules")
test -s "$modules/modules.dep"
test -z "$(find "$modules" ! -type d ! -type f -print -quit)"
printf '%s  %s\n' 74c5925c2cb4d1d837b88ada3cef177e409f11ae8ae02953b96874085e44df7f "$config" | sha256sum -c -
mkdir "$build"
cp "$config" "$build/.config"
export PATH="$PATH:$host" ARCH=arm CROSS_COMPILE="$host/arm-linux-"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
case "$release" in
    6.12.119-lcd-net-revival-direct-services)
        image_hash=8c8124b7252b5b8cc8614fd55860aa0667a3dd246879f65a3d19586d899bea37 ;;
    6.12.119-lcd-lab-revival-direct-services)
        # Revert lcd-network.config to recover the earlier LCD console profile.
        "$src/scripts/config" --file "$build/.config" --set-str LOCALVERSION "-lcd-lab-revival-direct-services" \
            -d IP_MULTICAST -d CRYPTO_USER_API_SKCIPHER -d EXT4_FS_POSIX_ACL
        export KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026' KBUILD_BUILD_HOST=lab
        image_hash=58fe7dd5eb837bd23ace00593e7da98313b056f8d6b993fd4469dba8e6d54039 ;;
    *) echo "Unsupported module release: $release" >&2; exit 1 ;;
esac
make -C "$src" O="$build" olddefconfig
cp "$build/.config" "$build/incumbent.config"

# Select additional in-tree objects in Kbuild only. Changing Kconfig for
# parity would also change dmaengine.o in the installed LCD kernel.
make -C "$src" O="$build" -j"${REVIVAL_JOBS:-7}" zImage modules \
    CONFIG_MD_RAID0=m CONFIG_MD_RAID10=m CONFIG_MD_RAID456=m CONFIG_XOR_BLOCKS=m \
    CONFIG_ASYNC_CORE=m CONFIG_ASYNC_MEMCPY=m CONFIG_ASYNC_XOR=m CONFIG_ASYNC_PQ=m \
    CONFIG_ASYNC_RAID6_RECOV=m CONFIG_RAID6_PQ=m CONFIG_LIBCRC32C=m
cmp "$build/incumbent.config" "$build/.config"
test "$(cat "$build/include/config/kernel.release")" = "$release"
printf '%s  %s\n' "$image_hash" \
    "$build/arch/arm/boot/zImage" | sha256sum -c -
make -C "$src" O="$build" INSTALL_MOD_PATH="$build/rebuilt" INSTALL_MOD_STRIP=1 modules_install
rebuilt=$build/rebuilt/lib/modules/$release
for module in md-mod raid1; do
    cmp "$modules/kernel/drivers/md/$module.ko" "$rebuilt/kernel/drivers/md/$module.ko"
done

# Retain the incumbent tree, including its reviewed CESA module selection.
tree=$build/modroot/lib/modules/$release
mkdir -p "$tree"
cp -R "$modules/." "$tree/"
addons=(drivers/md/{raid0,raid10,raid456} crypto/xor
    crypto/async_tx/{async_tx,async_memcpy,async_xor,async_pq,async_raid6_recov}
    lib/libcrc32c lib/raid6/raid6_pq)
for module in "${addons[@]}"; do
    path=kernel/$module.ko
    test ! -e "$tree/$path"
    install -D -m 0644 "$rebuilt/$path" "$tree/$path"
    printf '%s\n' "$path" >>"$tree/modules.order"
done
depmod -b "$build/modroot" -e -F "$build/System.map" "$release" 2>"$build/depmod.log" ||
    { cat "$build/depmod.log" >&2; exit 1; }
if [[ -s $build/depmod.log ]]; then cat "$build/depmod.log" >&2; exit 1; fi
python3 "$(dirname -- "$0")/check-raid-modules.py" "$tree"
(cd "$build/modroot" && find lib/modules -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) >"$build/SHA256SUMS"
printf 'Verified p1 module tree: %s\n' "$tree"
