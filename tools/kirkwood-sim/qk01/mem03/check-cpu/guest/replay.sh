#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# ARM926 guest only. No host insertion, networking or disks.
set -euo pipefail
umask 077
if (( $# != 8 )); then
  echo 'usage: bash replay.sh LINUX GUEST_BUILD CROSS_PREFIX QEMU_ARM DTB RUNTIME_FIXTURE LOAD_PARAM NEW_OUTPUT' >&2
  exit 2
fi
src=$(cd "$(dirname "$0")" && pwd)
linux=$(realpath -e "$1")
guest=$(realpath -e "$2")
cross=$3
qemu=$(realpath -e "$4")
dtb=$(realpath -e "$5")
runtime=$(realpath -e "$6")
helper=$(realpath -e "$7")
out=$(realpath -m "$8")
[[ $cross == /* ]]
mkdir "$out"
cd "$out"
cp "$src"/{guest.list,init} .
cp "$runtime"/{busybox,runtime-libc,runtime-loader,gen_init_cpio,guest-exit} .
cp "$helper" load-param
sha256sum --check <<'HASH'
6dcfb93226fb5b0632e35c5fed2ffeacf2bf4fad33f018e8ea16db2694fc8788  busybox
476baf54a5b9f431893d1be9e8ab928044e0f677ef5eb33e799cb8dc6d4fc2a2  runtime-libc
73e0747363fae39ca25af56065fcc4243c73804aaad26119623f947ccae92325  runtime-loader
ed3052e0530351aecd5352f83020da8071888995df11d42f0a0d3b22ebcc807e  load-param
9cebc331c98448fd023dd8e4da659b22978adba194e4e032155de7dc23f5b935  gen_init_cpio
f38f2ec1c77a415f77b36144b0bc3e9dad5ecf5b95c9d6af3fc12cc84f0ef6ab  guest-exit
HASH
(
  cd "$guest"
  sha256sum --check <<'HASH'
c82dcd8fd52d650f8eb76ac4983be655223807f7e7714dc85fb6577b3c46953d  .config
77512f50d41f5c2ed13b36bc920b88236918ffd269014ce128de21e23c676b1f  arch/arm/boot/zImage
f9b3179b1d5b214f966a65dbc292a69832fd87157bde7382e2533dde669ca476  Module.symvers
HASH
)
mkdir m
for n in mem03_old mem03_new; do cp "$src/param.c.in" "m/$n.c"; done
echo 'obj-m := mem03_old.o mem03_new.o' > m/Kbuild
ARCH=arm CROSS_COMPILE="$cross" make -s -j2 -C "$linux" O="$guest" M="$PWD/m" W=1 modules
./gen_init_cpio -t 1796052516 guest.list | gzip -n > image.gz
sha256sum guest.list init m/*.ko image.gz busybox runtime-libc runtime-loader load-param guest-exit > SHA256SUMS
timeout 60 "$qemu" -M versatilepb -cpu arm926 -m 256 -display none -monitor none -serial stdio \
  -nic none -no-reboot -kernel "$guest/arch/arm/boot/zImage" -dtb "$dtb" \
  -initrd image.gz -append 'console=ttyAMA0 rdinit=/init panic=1' >guest.log 2>&1
tr -d '\r' < guest.log | grep -E '^(PARAM |PASS_PARAM|GUEST_PARAM)' > markers.txt
diff -u - markers.txt <<'PASS'
PARAM mem03_old requested=1 readback=N
GUEST_PARAM_NEGATIVE=4
PARAM mem03_new requested=1 readback=Y
PARAM mem03_old requested=1 readback=N
PASS_PARAM_GUEST
GUEST_PARAM_EXIT=0
PASS
if grep -iE 'WARNING:|Oops:|panic -|BUG:' guest.log; then exit 1; fi
cat markers.txt
