#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Boot a private guest from immutable regular files. No device passthrough.
set -eu
umask 077
here=$(cd "$(dirname "$0")" && pwd)
: "${K:?zImage}" "${DT:?VersatilePB DTB}" "${QA:?qemu-system-arm}" "${CC:?ARM compiler}"
p1=$(realpath -e "$1")
worker=$(realpath -e "$2")
test -f "$p1" && test -f "$worker"
test "$(sha256sum <"$p1" | cut -d' ' -f1)" = 809b8018ee4db24978fd29785d406a3a7aa28e249a14ac40bc869cf8461d8e90
case "$p1$3" in *,*) exit 64 ;; esac
mkdir -- "$3"
out=$(realpath -e "$3")
cd "$here"
mkdir "$out/files"
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -static -s pipe.c -o "$out/files/pipe"
cp "$worker" "$out/files/sn"
chmod 755 "$out/files/sn"
cp guest.sh "$out/files/guest.sh"
mkfs.ext4 -O ^orphan_file -Fq -d "$out/files" "$out/tools.raw" 8M
sha256sum "$QA" "$K" "$DT" "$p1" "$worker" "$out/tools.raw" guest.sh run.sh pipe.c "$out/files/pipe" >"$out/inputs.sha256"
(
    sleep 5
    echo 'mount -t ext4 -o ro,noload /dev/sdb /mnt && sh -ex /mnt/guest.sh; echo DONE=$?; exec reboot -f'
) | timeout 62 "$QA" -M versatilepb -cpu arm926 -m 256 -nographic -no-reboot -nic none -audio none \
    -kernel "$K" -dtb "$DT" -drive file="$p1",if=scsi,format=raw,readonly=on \
    -drive file="$out/tools.raw",if=scsi,format=raw,readonly=on \
    -append 'root=/dev/sda rootwait ro rootflags=noload console=ttyAMA0,115200 init=/bin/sh' >"$out/console" 2>&1
sha256sum --quiet -c "$out/inputs.sha256"
python3 -B verify.py "$out" >"$out/report.json"
