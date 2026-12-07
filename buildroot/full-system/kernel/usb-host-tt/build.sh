#!/bin/bash
set -euo pipefail
if [[ $# != 3 ]]; then
    echo 'Usage: build.sh DIRECT_SERVICES_BUILD TOOLCHAIN_BIN NEW_DIR' >&2
    exit 2
fi

base=$(realpath "$1")
host=$(realpath "$2")
out=$(realpath -m "$3")
src=$(realpath "$base/source")
case "$out/" in
    "$base/"*|"$src/"*) echo 'Choose an output directory outside the input trees.' >&2; exit 2 ;;
esac
test "$(cat "$base/include/config/kernel.release")" = 6.12.119-revival-direct-services
cmp "$base/.config" "$base/artifacts/linux.config"

export LC_ALL=C PATH="$host:$PATH" ARCH=arm CROSS_COMPILE="$host/arm-linux-"
export KBUILD_BUILD_TIMESTAMP='2026-11-29 00:00:00 UTC'
export KBUILD_BUILD_USER=revival KBUILD_BUILD_HOST=build KBUILD_BUILD_VERSION=1

umask 077
mkdir "$out" "$out/modules" "$out/evidence"
scratch=$(mktemp -d "${TMPDIR:-/tmp}/revival-ehci-tt.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
work="$scratch/build"
mkdir "$work"
evidence="$out/evidence"

baseline_files=(.config Module.symvers vmlinux arch/arm/boot/zImage
    artifacts/revival-direct.uImage artifacts/modules.tar.gz)
(cd "$base" && sha256sum -- "${baseline_files[@]}") > "$evidence/baseline.sha256"
cp -a --reflink=auto "$base/." "$work"
"$src/scripts/config" --file "$work/.config" -e USB_EHCI_ROOT_HUB_TT
make -C "$src" O="$work" olddefconfig > "$evidence/config.log" 2>&1
"$src/scripts/diffconfig" "$base/.config" "$work/.config" > "$evidence/kconfig.diff"
test "$(cat "$evidence/kconfig.diff")" = ' USB_EHCI_ROOT_HUB_TT n -> y'
make -j"${REVIVAL_JOBS:-4}" -C "$src" O="$work" modules > "$evidence/modules.log" 2>&1
make -j"${REVIVAL_JOBS:-4}" -C "$src" O="$work" zImage > "$evidence/kernel.log" 2>&1

for file in Module.symvers vmlinux arch/arm/boot/zImage; do
    cmp "$base/$file" "$work/$file"
    printf 'Byte-identical after rebuild: %s\n' "$file"
done | tee "$evidence/kernel-identity.log"
(cd "$base" && sha256sum -c "$evidence/baseline.sha256") > "$evidence/baseline-integrity.log"
cp "$work/.config" "$out/linux.config"

(cd "$base" && find . -type f -name '*.ko' ! -path './modroot/*' | sort) > "$scratch/modules.original"
(cd "$work" && find . -type f -name '*.ko' ! -path './modroot/*' | sort) > "$scratch/modules.variant"
cmp "$scratch/modules.original" "$scratch/modules.variant"
while IFS= read -r module; do
    if ! cmp -s "$base/$module" "$work/$module"; then
        printf '%s\n' "$module"
    fi
done < "$scratch/modules.original" > "$evidence/changed-modules.txt"
test "$(cat "$evidence/changed-modules.txt")" = './drivers/usb/host/ehci-hcd.ko'

for module in ehci-hcd ehci-orion ehci-pci; do
    original="$base/drivers/usb/host/$module.ko"
    variant="$work/drivers/usb/host/$module.ko"
    for field in name vermagic depends alias license; do
        modinfo -F "$field" "$original" > "$scratch/old"
        modinfo -F "$field" "$variant" > "$scratch/new"
        cmp "$scratch/old" "$scratch/new"
    done
    for object in "$original" "$variant"; do
        role=original
        [[ "$object" == "$original" ]] || role=variant
        "${CROSS_COMPILE}nm" -u "$object" | awk '{print $NF}' | sort > "$scratch/$role.imports"
        "${CROSS_COMPILE}nm" -g --defined-only "$object" |
            awk '{print $(NF-1), $NF}' | sort > "$scratch/$role.globals"
        "${CROSS_COMPILE}readelf" -A "$object" > "$scratch/$role.attributes"
    done
    for check in imports globals attributes; do
        cmp "$scratch/original.$check" "$scratch/variant.$check"
    done
    "${CROSS_COMPILE}strip" --strip-debug -o "$out/modules/$module.ko" "$variant"
    printf '%s %s [%s]\n' "$module" "$(modinfo -F vermagic "$variant")" "$(modinfo -F depends "$variant")"
done | tee "$evidence/module-abi.log"

for role in original variant; do
    tree=$base
    [[ "$role" == original ]] || tree=$work
    "${CROSS_COMPILE}objdump" -d --disassemble=ehci_reset "$tree/drivers/usb/host/ehci-hcd.ko" \
        > "$evidence/ehci_reset.$role.txt"
done

cd "$out"
find linux.config modules evidence -type f -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum -c SHA256SUMS
