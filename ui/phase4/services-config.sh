#!/bin/sh
# Kconfig selection only. No packages compiled.
set -eu

if [ "$#" -ne 1 ]; then
    printf 'Uso: %s DIRECTORY_SORGENTE_BUILDROOT_2025.02.20\n' "$0" >&2
    exit 2
fi
source_dir=$(realpath "$1")
workspace=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -r "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
make -s -C "$source_dir" O="$tmp" BR2_EXTERNAL="$workspace/buildroot" revival_qemu_armv5_defconfig >/dev/null
for symbol in SAMBA4 NFS_UTILS NFS_UTILS_NFSV4 NUT SMARTMONTOOLS RSYNC; do
    printf 'BR2_PACKAGE_%s=y\n' "$symbol"
done >> "$tmp/.config"
make -s -C "$source_dir" O="$tmp" olddefconfig >/dev/null 2>"$tmp/config-warnings"
printf 'Profilo 1 · ARMv5 EABI musl\n'
grep -E '^BR2_(TOOLCHAIN_USES_MUSL|PACKAGE_(NFS_UTILS(_NFSV4|_RPC_NFSD)?|NUT|RSYNC|SMARTMONTOOLS))=y$' "$tmp/.config"
if grep -q '^BR2_PACKAGE_SAMBA4=y$' "$tmp/.config"; then
    echo 'Samba selezionato contro le attese per Buildroot 2025.02.20' >&2
    exit 1
fi
echo 'Samba non selezionabile'

sed -i '/BR2_TOOLCHAIN_EXTERNAL_BOOTLIN_ARMV5_EABI_MUSL_STABLE=/d; /BR2_TOOLCHAIN_EXTERNAL_BOOTLIN_ARMV5_EABI_GLIBC_STABLE/d' "$tmp/.config"
printf 'BR2_TOOLCHAIN_EXTERNAL_BOOTLIN_ARMV5_EABI_GLIBC_STABLE=y\nBR2_PACKAGE_SAMBA4=y\n' >> "$tmp/.config"
make -s -C "$source_dir" O="$tmp" olddefconfig >/dev/null 2>"$tmp/config-warnings"
printf '\nProfilo 2 · ARMv5 EABI glibc dinamica\n'
grep -E '^BR2_(TOOLCHAIN_USES_GLIBC|SHARED_LIBS|PACKAGE_(SAMBA4|GNUTLS|LIBXCRYPT|HOST_PYTHON3))=y$' "$tmp/.config"
grep -qx 'BR2_PACKAGE_SAMBA4=y' "$tmp/.config"
grep -qx '# BR2_PACKAGE_SAMBA4_ADS is not set' "$tmp/.config"
echo 'Samba standalone selezionabile. Build e misure RAM non eseguite.'
