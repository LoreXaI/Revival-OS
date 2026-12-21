#!/bin/bash
set -euo pipefail
umask 077
: "${CC:?}" "${QEMU:?}" "${KERNEL:?}" "${DTB:?}" "${KIT:?}"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -s -static -o "$tmp/permissions" permissions.c
cat > "$tmp/init" <<'INIT'
#!/bin/busybox sh
/permissions --guest-initramfs
/bin/busybox cat <<RESULT
DAC_EXIT=$?
RESULT
/guest-exit
INIT
cat > "$tmp/cpio.list" <<LIST
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
dir /bin 0755 0 0
dir /fixture 0755 0 0
file /init $tmp/init 0755 0 0
file /bin/busybox $KIT/busybox 0755 0 0
file /guest-exit $KIT/guest-exit 0755 0 0
file /permissions $tmp/permissions 0755 0 0
LIST
"$KIT/gen_init_cpio" -t 1796052516 "$tmp/cpio.list" | gzip -n -1 > "$tmp/root.gz"
for item in "$QEMU" "$DTB" "$KERNEL" "$tmp/root.gz" "$tmp/permissions"; do
    sha256sum "$item" | cut -d ' ' -f1 >&2
done
timeout -k 2 20 "$QEMU" -M versatilepb -cpu arm926 -m 256 -display none -monitor none -serial stdio \
  -icount shift=3,sleep=off -nic none -no-reboot -kernel "$KERNEL" -dtb "$DTB" \
  -initrd "$tmp/root.gz" -append 'console=ttyAMA0 rdinit=/init panic=1' >"$tmp/log" 2>&1
tr -d '\r' <"$tmp/log" | grep '^DAC' >"$tmp/records"
cat "$tmp/records"
test "$(grep -c '^DAC ' "$tmp/records")" = 16
grep -qx DAC_CLEAN "$tmp/records"
grep -qx DAC_EXIT=0 "$tmp/records"
