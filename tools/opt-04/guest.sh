grep -q 'opt01.synthetic=1' /proc/cmdline
grep '^/dev/.* / ext4 ' /proc/mounts || grep ' / ext4 ' /proc/mounts
test "$(cat /sys/block/sda/sda2/size)" = 65536
state=/var/lib/revival-state
m=$state/storage-maintenance
s=$state/storage-standby
mkdir -p /run/revival-storage-health
mkfs.ext4 -qF -U "$(cat /etc/revival/state-uuid)" /dev/sda2
mount -t ext4 -o rw,nosuid,nodev,noexec /dev/sda2 "$state"
chmod 700 "$state"
/usr/sbin/revival-state require
exec 8>/run/revival-storage-health/sample.lock 9>/run/revival-raid-startup.lock
umask 077
pair() {
    for branch in ${2:-ref new}; do
        /mnt/check "$1" "$branch" > "/tmp/$branch"
    done
    cmp /tmp/ref /tmp/new || { cat /tmp/ref /tmp/new; exit 32; }
    echo "SAME $1 $(cat /tmp/new)"
}
sed 's/^smart_minutes.*/smart_minutes	45/' /usr/lib/revival/storage-defaults.tsv > "$m"
echo 60 > "$s"
pair warm
pair valid
pair reverse "new ref"
pair valid2
pair reverse2 "new ref"
pair valid3
pair reverse3 "new ref"
cp "$m" /tmp/base
for value in off 30 90 120 31; do echo "$value" >"$s"; pair "timer-$value"; done
rm "$s"; pair maintenance
echo 30 >"$s"
chmod 0644 "$m"; pair mode
cp /tmp/base "$m"; chmod 0600 "$m"
echo invalid >>"$m"; pair malformed
cp /tmp/base "$m"
sed -i 's/^smart_minutes.*/smart_minutes	0/' "$m"; pair bound
rm "$m"; pair timer
ln -s /tmp/base "$m"; pair link
rm "$m"; cp /tmp/base "$m"
mount -o remount,ro,nosuid,nodev,noexec /dev/sda2 "$state"
pair readonly
umount "$state"
pair absent
exec 8>&- 9>&-
mkdir /tmp/mock
(cd /tmp/mock && /mnt/mock)
(cd /tmp/mock && touch disk && /mnt/bench)
sh -e /mnt/keeper-check.sh /mnt/keeper-p /mnt/trial-p
sh -e /mnt/keeper-check.sh /mnt/keeper /mnt/trial
test -z "$(grep /usr/sbin/revival-storage-health-c /proc/self/mountinfo)"
echo OPT04-OK
