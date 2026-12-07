#!/bin/bash
set -euo pipefail

if [[ $# != 5 ]]; then
    printf 'Uso: %s LINUX_SRC TOOLCHAIN_BIN FIRSTBOOT_BUNDLE KEXEC DIRECTORY_NUOVA\n' "$0" >&2
    exit 2
fi
here=$(dirname "$(realpath "$0")")
linux=$(realpath "$1")
toolchain=$(realpath "$2")
frozen=$(realpath "$3")
kexec=$(realpath "$4")
work=$(realpath -m "$5")
host_python=$(command -v python3)
umask 077
mkdir "$work" "$work/kernel" "$work/append"

(
    cd "$frozen"
    sha256sum -c SHA256SUMS
    printf '%s\n' \
        'c0be0313cb81b1438e2ef5565181dd55a0176a980cada2412e9f11d21ca0e9bc  revival-firstboot.uImage' \
        'a7ae0ca802ae5b2937c113fe93597c86958a6e297cc68ca2ca8dd7447c982b8f  initramfs.cpio.gz' \
        '40fc52aee475eaff6a2b02599fde491156a69c3de98ab8807405be8c5fd11cbd  kirkwood.dtb' \
        '0b29c58c0c56e2886e93f2c0f6031de6c3f1c679c03963b8b6cee74075d16695  kirkwood.config' \
        | sha256sum -c
)
printf '%s  %s\n' 452b1876cd0466508c0792d9bfdd2c54187a62c960962eeef52a175558873967 "$kexec" | sha256sum -c

gzip -dc "$frozen/initramfs.cpio.gz" > "$work/initramfs.cpio"
install -m 0755 -D "$kexec" "$work/append/sbin/kexec"
touch -d @0 "$work/append/sbin/kexec"
(
    cd "$work/append"
    printf 'sbin/kexec\n' | cpio --quiet --create --append --format=newc --owner=0:0 \
        --reproducible --file="$work/initramfs.cpio"
)
gzip -n -c "$work/initramfs.cpio" > "$work/initramfs.cpio.gz"
cp "$frozen/initramfs.tsv" "$work/initramfs.tsv"
digest=$(sha256sum "$kexec")
printf 'file\t0755\t%s\t%s\t/sbin/kexec\n' "$(stat -c %s "$kexec")" "${digest%% *}" >> "$work/initramfs.tsv"

export PATH="$toolchain:$PATH" ARCH=arm CROSS_COMPILE="$toolchain/arm-linux-"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC' KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
cp "$frozen/kirkwood.config" "$work/kernel/.config"
"$linux/scripts/config" --file "$work/kernel/.config" \
    --set-str LOCALVERSION '-revival-bootstrap-kirkwood' \
    --set-str INITRAMFS_SOURCE "$work/initramfs.cpio" -e KEXEC -d CRASH_DUMP
make -C "$linux" O="$work/kernel" olddefconfig
for symbol in KEXEC INITRAMFS_FORCE CMDLINE_FORCE; do
    grep -Fxq "CONFIG_$symbol=y" "$work/kernel/.config"
done
make -j"${REVIVAL_JOBS:-6}" -C "$linux" O="$work/kernel" zImage
"$host_python" "$here/publish-bootstrap.py" --kernel "$work/kernel" --initramfs "$work/initramfs.cpio.gz" \
    --inventory "$work/initramfs.tsv" --baseline "$frozen" --output "$work/candidate"
