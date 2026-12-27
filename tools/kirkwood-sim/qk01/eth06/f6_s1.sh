#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Reconstruct S1 Direct + phase socket reuse from its public inputs.
set -euo pipefail
umask 077
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
here=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}" "${ROOTFS:?}"
mkdir "$1"
cd "$1"
export TMPDIR="$PWD"
git -C "$repo" archive 8caabe228351774008f58f93c66f67821f08e9f4 \
    buildroot/full-system/samba-s1 tools/smb-s1 | tar xf -
patch -s -p1 --batch --fuzz=0 < "$here/../mem02/samba/direct/s1-direct.patch"
patch -s -p1 --batch --fuzz=0 < "$here/../mem03/socket/both.patch"
sha256sum --check <<'PINS'
e86e49428ae46003c5054bfeca146993f108cfdcf442985b7149d443cacc924f  buildroot/full-system/samba-s1/tx.c
f623a6e64cba7845fc1ee0b91fd2b975a401b5e87c0132c490531b1f340381cf  tools/smb-s1/test.c
PINS
(cd "$HEADERS" && sha256sum --quiet -c "$TMPDIR/tools/smb-s1/headers.sha256")
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$HEADERS" -Ibuildroot/full-system/samba-s1 -Itools/smb-s1 -pthread -Wl,-z,now,-z,relro)
gcc "${flags[@]}" -fsanitize=undefined -fno-sanitize-recover=all -no-pie \
    "$here/f6_s1.c" -l:libnettle.so.8 -o host
"$CC" "${flags[@]}" "$here/f6_s1.c" "-L$ROOTFS/usr/lib" \
    "-Wl,-rpath-link,$ROOTFS/usr/lib:$ROOTFS/lib" -l:libnettle.so.8 -o arm
sizes=(128 256 960 1024 1920 2048 8192)
timeout 60 ./host nettle "${sizes[@]}" > host.csv
timeout 90 "$QEMU" -cpu arm926 -L "$ROOTFS" ./arm nettle "${sizes[@]}" > arm.csv
cmp arm.csv host.csv
timeout 60 ./host host-aesni "${sizes[@]}" > ops.csv
sha256sum arm host arm.csv host.csv ops.csv > SHA256SUMS
