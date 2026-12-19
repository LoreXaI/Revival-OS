#!/bin/bash
# Offline only. Rebuild on the frozen LCD Lab profile, using fresh directories.
set -euo pipefail
umask 077
if [[ $# != 4 ]]; then
    echo "Usage: $0 LINUX_ARCHIVE R4_LCD_KERNEL_DIR BASE_DTB NEW_DIR" >&2
    exit 2
fi
: "${CROSS_COMPILE:?set the ARM toolchain prefix}"
tests=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
repo=$(CDPATH='' cd -- "$tests/../../../../.." && pwd)
series=$repo/kernel/patches/6.12/ethernet
ctrl=$(realpath -e -- "$2")
dtb=$(realpath -e -- "$3")
out=$(realpath -s -- "$4")
src=$out/source
build=$out/build
driver=drivers/net/ethernet/marvell/mv643xx_eth
mkdir "$out"
mkdir "$build" "$out/artifacts"
export TMPDIR="$build" ARCH=arm
export KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026'
export KBUILD_BUILD_HOST=lab KBUILD_BUILD_USER=revival KBUILD_BUILD_VERSION=1
printf '%s  %s\n' e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06 "$ctrl/.config" \
    58fe7dd5eb837bd23ace00593e7da98313b056f8d6b993fd4469dba8e6d54039 "$ctrl/arch/arm/boot/zImage" \
    efed24ce092603a520508613507ec0363709bd1fceeb000392086e7a745ba799 "$dtb" | sha256sum --check
(cd "$ctrl/modroot" && sha256sum --check ../SHA256SUMS > "$out/modules.log")
awk '$3=="vmlinux"' "$ctrl/Module.symvers" | LC_ALL=C sort > "$out/r4.symvers"
test -s "$out/r4.symvers"
"$repo/kernel/scripts/prepare-mv643xx-lab.sh" "$1" "$src" stock
mapfile -t patches < "$series/series"
(cd "$series" && sha256sum series "${patches[@]}") > "$out/patches.sha256"
"${CROSS_COMPILE}gcc" --version > "$out/compiler.txt"
for stage in stock eth00 eth01 eth02 eth03 eth04; do
    modes=(off)
    if [[ $stage != stock ]]; then
        patch="$series/${patches[${stage#eth}]}"
        "$src/scripts/checkpatch.pl" --no-tree --no-signoff "$patch"
        patch --directory="$src" --batch --forward --fuzz=0 -p1 < "$patch"
        modes=(off on)
    fi
    for mode in "${modes[@]}"; do
        variant=$stage-$mode
        dest=$out/artifacts/$variant
        mkdir "$dest"
        echo "$variant"
        cp "$ctrl/.config" "$build/.config"
        if [[ $mode == on ]]; then
            "$src/scripts/config" --file "$build/.config" -e MV643XX_ETH_POLL_STATS
        fi
        make -C "$src" O="$build" olddefconfig > "$out/$variant.log" 2>&1
        sed '/CONFIG_MV643XX_ETH_POLL_STATS/d' "$build/.config" | cmp - "$ctrl/.config"
        if [[ $mode == on ]]; then
            grep -Fxq 'CONFIG_MV643XX_ETH_POLL_STATS=y' "$build/.config"
        elif [[ $stage != stock ]]; then
            grep -Fxq '# CONFIG_MV643XX_ETH_POLL_STATS is not set' "$build/.config"
        fi
        make -C "$src" O="$build" -j"${REVIVAL_JOBS:-4}" W=1 zImage >> "$out/$variant.log" 2>&1
        if grep 'mv643xx_eth.c:.*warning:' "$out/$variant.log"; then exit 1; fi
        if [[ $stage == stock ]]; then
            cmp "$build/arch/arm/boot/zImage" "$ctrl/arch/arm/boot/zImage"
        fi
        LC_ALL=C sort "$build/vmlinux.symvers" | cmp - "$out/r4.symvers"
        depmod -n -b "$ctrl/modroot" -e -F "$build/System.map" 6.12.119-lcd-lab-revival-direct-services \
            >/dev/null 2>"$out/$variant.depmod"
        test ! -s "$out/$variant.depmod"
        cp "$build/arch/arm/boot/zImage" "$build/.config" "$build/$driver.o" "$src/$driver.c" \
            "$build/vmlinux" "$build/System.map" "$dest/"
        cp "$build/arch/arm/boot/compressed/vmlinux" "$dest/compressed-vmlinux"
        "${CROSS_COMPILE}objcopy" --dump-section ".notes=$dest/notes" "$dest/vmlinux" /dev/null
        (cd "$dest" && sha256sum .config * > SHA256SUMS)
    done
done
python3 -B "$tests/check-wrappers.py" "$out/artifacts" "$dtb" "$out/builds.tsv"
"$tests/check-host.sh" "$out/artifacts" | tee "$out/fixtures.log"

# Separate ETH-04 compile checks for the optional netpoll controller.
for mode in off on; do
    netpoll=$out/netpoll-$mode
    mkdir "$netpoll"
    cp "$out/artifacts/eth04-$mode/.config" "$netpoll/.config"
    "$src/scripts/config" --file "$netpoll/.config" -e NETCONSOLE
    make -C "$src" O="$netpoll" olddefconfig > "$netpoll/build.log" 2>&1
    grep -Fxq 'CONFIG_NET_POLL_CONTROLLER=y' "$netpoll/.config"
    make -C "$src" O="$netpoll" -j"${REVIVAL_JOBS:-4}" W=1 "$driver.o" >> "$netpoll/build.log" 2>&1
    if grep 'mv643xx_eth.c:.*warning:' "$netpoll/build.log"; then exit 1; fi
    (cd "$netpoll" && sha256sum .config "$driver.o" > SHA256SUMS)
done
