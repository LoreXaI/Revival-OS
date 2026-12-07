#!/bin/bash
# Build the compact TS-419P+ direct-services kernel from the pinned source.
set -euo pipefail
umask 077

if [[ $# != 4 ]]; then
    printf 'Usage: %s LINUX_6.12.119_TAR_XZ TOOLCHAIN_HOST_BIN KIRKWOOD_DTB NEW_OUTPUT\n' "$0" >&2
    exit 2
fi

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
repo=$(dirname -- "$here")
archive=$(realpath -e -- "$1")
toolchain=$(realpath -e -- "$2")
dtb=$(realpath -e -- "$3")
output=$(realpath -s -- "$4")
hashes="$repo/buildroot/patches/linux/linux.hash"
expected=$(awk '$1 == "sha256" && $3 == "linux-6.12.119.tar.xz" {print $2}' "$hashes")
[[ $expected =~ ^[0-9a-f]{64}$ ]]
[[ -f $archive && -f $dtb && -x "$toolchain/arm-linux-gcc" ]]
if [[ -e $output || -L $output ]]; then
    printf 'Choose a new kernel build output directory.\n' >&2
    exit 2
fi
printf '%s  %s\n' "$expected" "$archive" | sha256sum --check

# Preserve the verified source used by the build for inspection and module rebuilds.
mkdir -- "$output"
mkdir -- "$output/source"
tar -xJf "$archive" --strip-components=1 -C "$output/source"
for patch in "$repo/buildroot/board/ts419/patches/linux/"*.patch; do
    patch --directory="$output/source" --batch --forward --fuzz=0 -p1 < "$patch"
done
bash "$repo/buildroot/full-system/kernel/build-direct.sh" \
    "$output/source" "$toolchain" "$here/kirkwood-services.defconfig" "$dtb" services "$output/kernel"
test "$(stat -c %s "$output/kernel/artifacts/revival-direct.uImage")" -le 2097152
grep -Fxq 'CONFIG_USB_EHCI_ROOT_HUB_TT=y' "$output/kernel/.config"
