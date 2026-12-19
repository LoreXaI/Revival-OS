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
        incumbent_md_hash=6ca6fab36a340bc8733e87ecd06d95ed9e48ad1492677f6b710768371f35c277
        image_hash=8c8124b7252b5b8cc8614fd55860aa0667a3dd246879f65a3d19586d899bea37 ;;
    6.12.119-lcd-lab-revival-direct-services)
        # Revert lcd-network.config to recover the earlier LCD console profile.
        "$src/scripts/config" --file "$build/.config" --set-str LOCALVERSION "-lcd-lab-revival-direct-services" \
            -d IP_MULTICAST -d CRYPTO_USER_API_SKCIPHER -d EXT4_FS_POSIX_ACL
        export KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026' KBUILD_BUILD_HOST=lab
        incumbent_md_hash=212c0b97a5dd1718cb6ec135deccc915ffec3f81f4b0984e01f4b6c5f502131c
        image_hash=58fe7dd5eb837bd23ace00593e7da98313b056f8d6b993fd4469dba8e6d54039 ;;
    *) echo "Unsupported module release: $release" >&2; exit 1 ;;
esac
md_path=kernel/drivers/md/md-mod.ko
printf '%s  %s\n' "$incumbent_md_hash" "$modules/$md_path" | sha256sum -c -
make -C "$src" O="$build" olddefconfig
grep -Fxq '# CONFIG_MODVERSIONS is not set' "$build/.config"
grep -Fxq '# CONFIG_MODULE_UNLOAD is not set' "$build/.config"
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
cmp "$modules/kernel/drivers/md/raid1.ko" "$rebuilt/kernel/drivers/md/raid1.ko"

# MD is modular in both LCD profiles. The patched core must preserve the
# existing imports, exports and loader ABI without replacing the NOR kernel.
for origin in modules rebuilt; do
    file=${!origin}/$md_path
    "${CROSS_COMPILE}nm" -u "$file" | LC_ALL=C sort >"$build/$origin.imports"
    "${CROSS_COMPILE}nm" "$file" | awk '$3 ~ /^__ksymtab_/ {print $3}' | LC_ALL=C sort >"$build/$origin.exports"
    test -s "$build/$origin.exports"
done
test "$(modinfo -F vermagic "$modules/$md_path")" = "$(modinfo -F vermagic "$rebuilt/$md_path")"
cmp "$build"/{modules,rebuilt}.imports
cmp "$build"/{modules,rebuilt}.exports

# Retain the incumbent tree, including its reviewed CESA module selection.
tree=$build/modroot/lib/modules/$release
mkdir -p "$tree"
cp -R "$modules/." "$tree/"
install -m 0644 "$rebuilt/$md_path" "$tree/$md_path"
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
python3 "$(dirname -- "$0")/check-raid-modules.py" --lcd-r4 "$tree"
(cd "$build/modroot" && find lib/modules -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) >"$build/SHA256SUMS"
printf 'Verified p1 module tree: %s\n' "$tree"
