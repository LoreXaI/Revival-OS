# Fragment only for the synthetic ARM926 guest.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
# Disposable synthetic image only. Block 4096 of this seeded ext4 is unused.
set -x
test "$parts" = " /dev/sdb3 /dev/sdc3"
test "$dev" = /dev/md0
test "$(cat /sys/block/sdb/sdb3/size)" = 131072
test "$(cat /sys/block/sdc/sdc3/size)" = 131072
sel=/sys/module/raid1/parameters/read_region_kb
grep -qx 0 "$sel"
probe() {
    echo STATE "$1"
    cat /proc/mdstat
    for attr in array_state metadata_version degraded sync_action last_sync_action mismatch_cnt; do
        echo MD "$attr" "$(cat "$md/$attr")"
    done
    for letter in sdb sdc sdd; do
        devname="$md/dev-${letter}3"
        if ! test -d "$devname"; then continue; fi
        echo DEVICE "$letter"
        for attr in state errors slot offset bad_blocks unacknowledged_bad_blocks; do
            echo ATTR "$attr"
            cat "$devname/$attr"
        done
        echo DEVICE-END
    done
    rc=0
    /usr/sbin/revival-storage-health-c bbl "$md" >/tmp/health || rc=$?
    echo HEALTH "$1" "$rc" "$(cat /tmp/health)"
    echo STATE-END "$1"
}
case @INJECTION@ in
 direct) side=sdb;;
 recover) side=sdd;;
esac
for f in /sys/block/$side/device/scsi_disk/*/max_retries; do echo 0 > "$f"; grep -qx 0 "$f"; done
echo 2 > "/sys/block/$side/device/timeout"
mdadm --assemble "$dev" $parts
test "$(cat /sys/block/md0/size)" = 130800
test "$(cat "$md/degraded")" = 0
test "$(cat "$md/sync_action")" = idle
probe before
dd if=payload of=/tmp/reference bs=4096 count=1
dd if=/tmp/reference of="$dev" bs=4096 seek=4096 count=1 conv=fsync
if test @INJECTION@ = recover; then
    mdadm --manage "$dev" --fail /dev/sdb3 --remove /dev/sdb3
    grep -qx 1 "$md/degraded"
    mdadm --add "$dev" /dev/sdd3
fi
sync
sleep .3
left=300
while test "$(cat "$md/sync_action")" != idle; do
    left=$((left-1))
    test "$left" -gt 0
    sleep .1
done
dmesg |grep -F "I/O error, dev $side, sector 34816 " | grep -F '(WRITE)'
set +x
probe latent
sync
echo 3 > /proc/sys/vm/drop_caches
dd if=/dev/sdc3 of=/tmp/peer bs=4096 skip=4096 count=1
dd if="/dev/${side}3" of=/tmp/failed bs=4096 skip=4096 count=1
cmp /tmp/reference /tmp/peer
sha256sum /tmp/reference /tmp/peer /tmp/failed
if cmp -s /tmp/reference /tmp/failed; then exit 71; fi
dd if="$dev" of=/tmp/logical bs=4096 skip=4096 count=1
cmp /tmp/reference /tmp/logical
echo DIRECT-READ-OK
mdadm --stop "$dev"
for d in /dev/sdc3 "/dev/${side}3"; do mdadm --examine "$d"; done
mdadm --assemble --readonly --run "$dev" /dev/sdc3 "/dev/${side}3"
probe reassembled
dd if="$dev" of=/tmp/reopened bs=4096 skip=4096 count=1
cmp /tmp/reference /tmp/reopened
e2fsck -fn "$dev"
mount -t ext4 -o ro,noload "$dev" "$data"
(cd "$data" && sha256sum -c /mnt/payload.sha)
umount "$data"
mdadm --stop "$dev"
echo REOPEN-OK
