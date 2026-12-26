#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Run only against the synthetic ARM926 guest. No real device is passed.
set -eu
umask 077
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
r=$1
case "$r" in /*) ;; *) exit 2 ;; esac
case "$r" in *[!A-Za-z0-9_./-]*) exit 2 ;; esac
mkdir "$r"
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -s -static -o "$r/probe" "$here/probe.c"
cat >"$r/init" <<'INIT'
#!/bin/busybox sh
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox sleep 2
/probe
/bin/busybox cat <<RESULT
ANON_EXIT=$?
RESULT
/guest-exit
INIT
cat >"$r/list" <<LIST
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
dir /proc 0755 0 0
dir /sys 0755 0 0
dir /bin 0755 0 0
file /init $r/init 0755 0 0
file /bin/busybox $KIT/busybox 0755 0 0
file /guest-exit $KIT/guest-exit 0755 0 0
file /probe $r/probe 0755 0 0
dir /vol 0755 0 0
dir /area 0700 0 0
dir /fixture-only 0700 0 0
LIST
"$KIT/gen_init_cpio" -t 1796052516 "$r/list" > "$r/initrd"
gzip -n -1 "$r/initrd"
truncate -s 64M "$r/scratch"
mkfs.ext4 -q -E nodiscard,lazy_itable_init=0,lazy_journal_init=0 "$r/scratch"
timeout -k 2 35 "$QEMU" -M versatilepb -cpu arm926 -m 256 -display none -monitor none -serial stdio \
  -icount shift=3,sleep=off -nic none -no-reboot -kernel "$KERNEL" -dtb "$DTB" \
  -device lsi53c895a,id=scsi -drive file="$r/scratch",format=raw,if=none,id=tmp \
  -device scsi-hd,bus=scsi.0,drive=tmp -initrd "$r/initrd.gz" \
  -append 'console=ttyAMA0 rdinit=/init panic=1' > "$r/guest.log" 2>&1
tr -d '\r' < "$r/guest.log" | grep -E '^(ANON_|NAMED_)' > "$r/markers.txt"
diff -u "$here/expected.txt" "$r/markers.txt"
