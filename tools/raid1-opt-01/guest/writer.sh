# Complete the first fsync with check active, cancel alongside further writes.
sync
echo 1024 > "$md/sync_speed_max"
echo check > "$md/sync_action"
(
    dd if=payload of="$data/first" bs=128K count=1 conv=fsync
    grep -qx check "$md/sync_action"
    touch /tmp/started
    dd if=payload of="$data/second" bs=128K conv=fsync
) &
child=$!
tries=200
until test -e /tmp/started; do
    tries=$((tries-1))
    test "$tries" -gt 0
    sleep 0.01
done
grep -qx check "$md/sync_action"
kill -0 "$child"
echo idle > "$md/sync_action"
wait "$child"
wait_done
echo system > "$md/sync_speed_max"
umount "$data"
mount -o ro,noload "$dev" "$data"
head -c 131072 payload > /tmp/first
cmp /tmp/first "$data/first"
cmp payload "$data/second"
clean_check check
echo WRITER-PASS
