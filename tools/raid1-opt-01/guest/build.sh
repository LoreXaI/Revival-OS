#!/bin/bash
# New private build only. SIM-08 ABI except for modular RAID1 and local suffix.
set -euo pipefail
umask 077
lab=$(realpath "$1")
dest=$(realpath -m "$2")
src=$(realpath "$(dirname "$0")"/../../..)
mkdir "$dest"
export TMPDIR="$dest"
tarball="$lab/kernel-sources/linux-6.12.119.tar.xz"
config="$lab/lab-results/sim-08/config-arm926"
echo "143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333  $tarball" | sha256sum -c
echo "da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019  $config" | sha256sum -c
tar -xJf "$tarball" -C "$dest"
cd "$dest/linux-6.12.119"
for p in "$src"/buildroot/board/ts419/patches/linux/000[89]-*.patch; do
    patch --fuzz=0 -p1 < "$p"
done
cp "$config" .config
scripts/config -m MD_RAID1 --disable LOCALVERSION_AUTO --set-str LOCALVERSION "-opt01"
export ARCH=arm CROSS_COMPILE="$lab/legacy-compat/local/publication/legal-ts419/per-package/toolchain-external-bootlin/host/opt/ext-toolchain/bin/arm-linux-"
tooling="$lab/rc25-maintenance-candidate.GYmmqC/qemu-hosttools/usr"
export PATH="$tooling/bin:$PATH" BISON_PKGDATADIR="$tooling/share/bison" M4="$tooling/bin/m4"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
make -s olddefconfig
grep -qx CONFIG_MD_RAID1=m .config
make -s -j4 zImage modules
sha256sum .config arch/arm/boot/zImage vmlinux drivers/md/raid*.ko > ../SHA256SUMS
cat include/config/kernel.release
