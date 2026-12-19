#!/bin/bash
set -euo pipefail
[[ $# -eq 6 ]] || { echo 'Usage: build-direct.sh SOURCE HOST_BIN CONTROL_CONFIG DTB builtin|modular|services NEW_DIR' >&2; exit 2; }
src=$(realpath "$1")
host=$(realpath "$2")
config=$(realpath "$3")
dtb=$(realpath "$4")
profile=$5
out=$(realpath -m "$6")
python=$(command -v python3)
case "$profile" in
    builtin) storage_flag=-e ;;
    modular|services) storage_flag=-m ;;
    *) exit 2 ;;
esac
umask 077
mkdir "$out" "$out/artifacts"
cp "$config" "$out/.config"
export PATH="$PATH:$host" ARCH=arm CROSS_COMPILE="$host/arm-linux-"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1
set_config=("$src/scripts/config" --file "$out/.config")
"${set_config[@]}" -e BLOCK -e BLK_DEV_INITRD -e RD_GZIP -e KERNEL_XZ \
    -d INITRAMFS_FORCE --set-str INITRAMFS_SOURCE '' -d KEXEC -d CRASH_DUMP \
    --set-str LOCALVERSION "-revival-direct-$profile" \
    -e CMDLINE_FORCE --set-str CMDLINE 'console=ttyS0,115200n8 rdinit=/init initrd=0xa00000,0x900000 panic=0' \
    -e PCI -e USB_SUPPORT -d MD_AUTODETECT -d MTD -d POWER_RESET -d WATCHDOG \
    -e SQUASHFS_XZ -e SQUASHFS_ZLIB
if [[ $profile == services ]]; then
    extra=(BLK_DEV_MD MD_RAID0 MD_RAID1 MD_RAID10 MD_RAID456 NFSD CRYPTO_DEV_MARVELL_CESA CRYPTO_USER_API_HASH)
    "${set_config[@]}" -e MODULES -e MD -m BLK_DEV_MD -m MD_RAID0 -m MD_RAID1 -m MD_RAID10 -m MD_RAID456 \
        -m NFSD -m CRYPTO_DEV_MARVELL_CESA -m CRYPTO_USER_API_HASH
elif [[ $profile == modular ]]; then
    "${set_config[@]}" -e MODULES -d MD
else
    "${set_config[@]}" -d MODULES -d MD
fi
storage=(PCI_MVEBU SCSI BLK_DEV_SD ATA SATA_MV EXT4_FS SQUASHFS USB USB_EHCI_HCD USB_EHCI_HCD_ORION USB_STORAGE)
for option in "${storage[@]}"; do
    "${set_config[@]}" "$storage_flag" "$option"
done
make -C "$src" O="$out" olddefconfig
wanted=y
[[ $profile == builtin ]] || wanted=m
for option in "${storage[@]}"; do
    grep -Fxq "CONFIG_$option=$wanted" "$out/.config" || { echo "Missing $option=$wanted" >&2; exit 1; }
done
if [[ $profile == services ]]; then
    for option in "${extra[@]}"; do
        grep -Fxq "CONFIG_$option=m" "$out/.config"
    done
fi
make -j"${REVIVAL_JOBS:-7}" -C "$src" O="$out" zImage
if [[ $profile != builtin ]]; then
    make -j"${REVIVAL_JOBS:-7}" -C "$src" O="$out" modules
    make -C "$src" O="$out" INSTALL_MOD_PATH="$out/modroot" INSTALL_MOD_STRIP=1 modules_install
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --exclude='*/build' \
        -czf "$out/artifacts/modules.tar.gz" -C "$out/modroot" lib/modules
fi
cp "$out/.config" "$out/artifacts/linux.config"
cp "$dtb" "$out/artifacts/kirkwood.dtb"
cp "$out/arch/arm/boot/zImage" "$out/artifacts/zImage"
repo=$(CDPATH='' cd -- "$(dirname -- "$0")/../../.." && pwd)
"$python" - "$repo" "$out" "$profile" <<'PY'
from pathlib import Path
import runpy
import sys

repo, output = map(Path, sys.argv[1:3])
sys.path.insert(0, str(repo / "recovery/nor-lab"))
legacy = runpy.run_path(str(repo / "recovery/nor-lab/simulate.py"))["legacy"]
artifacts = output / "artifacts"
payload = (artifacts / "zImage").read_bytes() + (artifacts / "kirkwood.dtb").read_bytes()
image = legacy(payload, 2, 0, 0x04000000, b"Revival Kirkwood direct")
(artifacts / "revival-direct.uImage").write_bytes(image)
print(f"{sys.argv[3]}: uImage={len(image)} B, margin={0x200000 - len(image)} B")
PY
(cd "$out/artifacts" && sha256sum -- * > SHA256SUMS)
