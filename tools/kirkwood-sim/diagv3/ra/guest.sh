set -eu
grep -qw v3.synthetic=1 /proc/cmdline
test "$(cat /sys/block/sdb/size)" = 131072
test "$(cat /sys/block/sdc/size)" = 131072
test -e /proc/revival_ra
mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb3 /dev/sdc3
mkfs.ext4 -q /dev/md0
mkdir /tmp/data
mount /dev/md0 /tmp/data
ra=/sys/block/md0/queue/read_ahead_kb
old=$(cat "$ra")
echo 128 > "$ra"
/mnt/fixture seed
for mode in guard grow gap cap; do
    test "$mode" != cap || echo 1024 > "$ra"
    sync
    echo 3 >/proc/sys/vm/drop_caches
    /mnt/fixture "$mode"
done
echo "$old" > "$ra"
umount /tmp/data
mdadm --stop /dev/md0
echo PASS-RA
