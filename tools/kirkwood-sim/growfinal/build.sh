#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Separate, private H3 source tree. No image packaging or board access.
set -euo pipefail
umask 077
r=$(realpath -e "$1")
out=$(realpath -m "$2")
patches=$(realpath -e "$(dirname "$0")/patches")
base="$r/out/lab-results/grow512-191/build/target2"
test "$(git -C "$r" rev-parse HEAD)" = 48dbb568ffedd322ef8634f4c25f8de92a6c4c49
recipe="$r/tools/grow512-191/build/build.sh"
echo "17eb541d86503621a3896ae0893052546958af86c4e08e8f888ebb530708106b  $recipe" | sha256sum --check
export CROSS_COMPILE=$(awk 'NR==1 {sub(/gcc$/, "", $3); print $3}' "$base/obj/mm/.readahead.o.cmd")
export ARCH=arm KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026'
export KBUILD_BUILD_HOST=lab KBUILD_BUILD_USER=revival KBUILD_BUILD_VERSION=1 LC_ALL=C
unset KBUILD_OUTPUT LOCALVERSION KCFLAGS
export JOBS=4
tools="$r/out/lab-results/eth-06/a/f6-92/inverse/tools/usr"
if [[ -x $tools/bin/flex ]]; then
    export M4="$tools/bin/m4" PATH="$tools/bin:$PATH" BISON_PKGDATADIR="$tools/share/bison"
fi
profiles=(G512 G512-R E256 E256-R return)
case ${3:-original} in
    original) ;;
    M2) profiles=(G512 M2 return) ;;
    *) exit 2 ;;
esac
mkdir "$out"
bash "$recipe" "$r/out/kernel-sources/linux-6.12.119.tar.xz" "$base/obj/.config" "$out/tree"
cd "$out/tree"
export TMPDIR=$PWD
# Take the complete module overrides from the pinned candidate recipe.
recipe2="$r/kernel/candidate-191/build.sh"
echo "eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856  $recipe2" | sha256sum --check
mapfile -t opt < <(sed -n '/^opt=(/,/)/p' "$recipe2" | grep -oE 'CONFIG_[A-Z0-9_]+=m')
test "${#opt[@]}" = 11
restore() {
    cmp "$base/src/mm/readahead.c" src/mm/readahead.c
    cmp "$base/obj/arch/arm/boot/zImage" obj/arch/arm/boot/zImage
    cmp "$base/obj/mm/readahead.o" obj/mm/readahead.o
}
restore
for m in "${profiles[@]}"; do
    if [[ $m != G512 ]]; then
        if [[ $m != return ]]; then
            patch --batch --forward --fuzz=0 -p1 -d src < "$patches/$m.patch"
        fi
        make -s -C src O="$PWD/obj" -j"$JOBS" zImage modules "${opt[@]}"
    fi
    cmp "$base/obj/.config" obj/.config
    cmp "$base/obj/Module.symvers" obj/Module.symvers
    (cd obj && find . -name '*.ko' -type f -print0 | sort -z | xargs -0 sha256sum) > "$out/$m.modules"
    cmp "$out/G512.modules" "$out/$m.modules"
    cp obj/arch/arm/boot/zImage "$out/$m.zImage"
    cp obj/mm/readahead.o "$out/$m.o"
    if [[ $m != G512 && $m != return ]]; then
        patch --batch --reverse --fuzz=0 -p1 -d src < "$patches/$m.patch"
        cmp "$base/src/mm/readahead.c" src/mm/readahead.c
    fi
done
restore
(cd "$out" && sha256sum *.modules *.zImage *.o > SHA256SUMS)
