#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")"/.. && pwd)
work=${1:?usage: build-services.sh WORK_DIRECTORY [qemu|ts419]}
target=${2:-qemu}
case "$target" in
    qemu|ts419) ;;
    *) echo "Unknown target: $target" >&2; exit 2 ;;
esac

version=2025.02.20
archive="buildroot-$version.tar.xz"
sha256=fa79fa606387b3d485a6cfd30eb2302b2cc30775ffb668f2a1269ff4c9674b6b
mkdir -p "$work"
cd "$work"
if [ ! -r "$archive" ]; then
    curl -fsSL "https://buildroot.org/downloads/$archive" -o "$archive.download"
    mv "$archive.download" "$archive"
fi
printf '%s  %s\n' "$sha256" "$archive" | sha256sum -c -
if [ ! -d "buildroot-$version" ]; then
    tar xf "$archive"
fi
dl=${REVIVAL_DL_DIR:-"$PWD/dl"}
jobs=${REVIVAL_JOBS:-4}
output="$PWD/services_$target-build"
make -C "buildroot-$version" O="$output" BR2_EXTERNAL="$here" "revival_services_${target}_armv5_defconfig"
make -j"$jobs" -C "buildroot-$version" O="$output" BR2_DL_DIR="$dl"
(
    cd "$output/images"
    case "$target" in
        qemu) sha256sum zImage versatile-pb.dtb rootfs.ext4 > SHA256SUMS ;;
        ts419) sha256sum zImage kirkwood-ts419-6282.dtb rootfs.cpio.gz > SHA256SUMS ;;
    esac
    sha256sum -c SHA256SUMS
)
