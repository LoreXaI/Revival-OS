# Fragment only for the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
set -x
test "$parts" = " /dev/sdb3 /dev/sdc3"
test "$dev" = /dev/md0
test "$(cat /sys/block/sdb/sdb3/size)" = 131072
test "$(cat /sys/block/sdc/sdc3/size)" = 131072
test "$(cat /sys/block/sdb/sdb3/start)" = 2048
test "$(cat /sys/block/sdc/sdc3/start)" = 2048
case @INJECTION@ in sb0) side=sdb;; sb1) side=sdc;; esac
for f in /sys/block/$side/device/scsi_disk/*/max_retries; do echo 0 > "$f"; grep -qx 0 "$f"; done
echo 2 > "/sys/block/$side/device/timeout"
tool=/mnt/storage-bbl-meta
save=/tmp/archive
mkdir -m 700 "$save"
"$tool" save $parts "$save" >/tmp/saved
"$tool" reconcile $parts "$save" >/tmp/pre
cmp /tmp/saved /tmp/pre
cat /tmp/pre
rc=0
mdadm --assemble --readonly --update=bbl "$dev" $parts || rc=$?
echo UPDATE-RC "$rc"
cat /proc/mdstat
dmesg |grep -F "I/O error, dev $side, sector 133104 " | grep -F '(WRITE)'
if test -e "$md/array_state"; then
    cat "$md/array_state"
    mdadm --stop "$dev"
fi
for d in $parts; do mdadm --examine "$d"; done
"$tool" plan $parts "$save" >/tmp/a
"$tool" reconcile /dev/sdc3 /dev/sdb3 "$save" >/tmp/b
cat /tmp/b
cmp /tmp/a /tmp/b
if "$tool" verify $parts "$save"; then exit 31; fi
echo META-EIO-END
