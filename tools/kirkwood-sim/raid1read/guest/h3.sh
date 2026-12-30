#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
root=$(realpath -m "$1")
obj="$R/out/lab-results/eth-06/a/napi96/a/obj"
bash "$here/../../asym01/convergence/nfs/h3-prep.sh" "$R" "$R/out/kernel-sources/linux-6.12.119.tar.xz" "$obj/.config" "$root"
export ARCH=arm KBUILD_BUILD_TIMESTAMP='Mon Nov 30 16:28:36 CET 2026'
export KBUILD_BUILD_HOST=lab KBUILD_BUILD_USER=revival KBUILD_BUILD_VERSION=1 LC_ALL=C
unset KBUILD_OUTPUT LOCALVERSION KCFLAGS
cd "$root"
echo 'ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615  src/drivers/md/raid1.c'|sha256sum -c -
awk '$3!="drivers/md/raid1"' "$obj/Module.symvers" > exports
echo 'daf240c89b4283916ac8cb6ac37858da63297f35cbfb91575d5b1247d50cf9fb  '"$obj/Module.symvers"|sha256sum -c -
make -s -C src O="$root/obj" -j4 modules_prepare
for profile in U RR; do
    if test "$profile" = RR; then patch -p1 --fuzz=0 -d src < "$here/../md/RR-LBA.patch"; fi
    make -s -C src O="$root/obj" -j3 drivers/md/raid1.o
    (cd obj
      scripts/mod/modpost -M -E -i ../exports drivers/md/raid1.o
      cmp drivers/md/raid1.mod.c "$obj/drivers/md/raid1.mod.c"
      "${CROSS_COMPILE}ld" -r -EL -z noexecstack --no-warn-rwx-segments --build-id=sha1 \
         -T "$obj/scripts/module.lds" -o drivers/md/raid1.ko drivers/md/raid1.o \
         "$obj/drivers/md/raid1.mod.o" "$obj/.module-common.o")
    "${CROSS_COMPILE}strip" --strip-debug obj/drivers/md/raid1.ko -o "$profile.ko"
    "${CROSS_COMPILE}objdump" -dr "$profile.ko" > "$profile.S"
    "${CROSS_COMPILE}nm" -u "$profile.ko" | sort > "$profile.imports"
    grep -q raid1_different "$profile.S"
    sha256sum "$profile.ko" src/drivers/md/raid1.c
done
cmp "$obj/.config" obj/.config
echo 'ed2943928439275a0230b677c9e223c97c02a59ea23ac0ca16b8433390924051  U.ko' | sha256sum -c -
