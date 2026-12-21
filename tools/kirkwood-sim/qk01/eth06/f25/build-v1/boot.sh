#!/bin/bash
set -euo pipefail
umask 077
here="$PWD"
mkdir "$F25_DIR/$1"
cd "$F25_DIR/$1"
cp "$here"/{init,cpio.list} .
cp "$GUEST_TOOLS"/{busybox,guest-exit} .
"$CC" -march=armv5te -marm -mfloat-abi=soft -static -O2 -Wall -Wextra -Werror "$here/check.c" -o check
"$GUEST_TOOLS/gen_init_cpio" -t 1796052516 cpio.list | gzip -n > image.cpio.gz
timeout -k 3 55 "$QARM" -M versatilepb -cpu arm926 -smp 1 -m 256 -display none -monitor none -serial stdio \
  -nic none -no-reboot -kernel "$F25_DIR/guest.zImage" -dtb "$DTB" -initrd image.cpio.gz \
  -append 'console=ttyAMA0 rdinit=/init panic=1' >console.txt 2>&1
grep '^F25_' console.txt
grep -qx $'F25_EXIT 0\r' console.txt
grep -q '^F25_OK ' console.txt
