# In guest.py only. /dev/sdd is a private scratch SCSI image.
set -ex
umask 077
state=/var/lib/revival-state
data=/srv/revival/data
bin=/usr/libexec/revival
scenario=$(cat /mnt/scenario)
test "$(uname -m)" = armv5tel || test "$(uname -m)" = armv5tejl
grep -q 'opt01.synthetic=1' /proc/cmdline
test "$(cat /sys/block/sdd/device/model | cut -c1-4)" = QEMU
mkfs.ext4 -qF /dev/sdd
mount -t ext4 -o rw,nosuid,nodev,noexec /dev/sdd "$state"
chmod 700 "$state"
cp -a "$bin" /run/libexec
mount -o bind /run/libexec "$bin"
cp /mnt/storage-bbl-meta "$bin/"
cp -a /usr/sbin /run/sbin
mount -o bind /run/sbin /usr/sbin
cp -a /etc/init.d /run/init
mount -o bind /run/init /etc/init.d
cat >/usr/sbin/revival-state <<'STUB'
#!/bin/sh
test "$1" = require && test ! -f /run/no-state && grep -q '^/dev/sdd /var/lib/revival-state ext4 rw,nosuid,nodev,noexec' /proc/mounts
STUB
cp /mnt/managed "$bin/storage-layout-managed"
chmod 755 /usr/sbin/revival-state "$bin/storage-layout-managed"
rm -f /usr/sbin/smartctl
cat >/usr/sbin/smartctl <<'STUB'
#!/bin/sh
case "$2" in
 /dev/sdb) echo 'Serial Number: disk-a' ;;
 /dev/sdc) echo 'Serial Number: disk-b' ;;
 *) echo "Serial Number: other-${2##*/}" ;;
esac
STUB
chmod 755 /usr/sbin/smartctl
for name in /usr/sbin/revival-smb-read-only /usr/sbin/revival-nfs-read-only /usr/sbin/revival-amule /usr/sbin/revival-sftp-data /usr/sbin/revival-storage-maintenance /etc/init.d/S53revival-rtorrent /etc/init.d/S46revival-storage-maintenance; do
 rm -f "$name"
 cat >"$name" <<'STUB'
#!/bin/sh
file=/run/${0##*/}.active
case "$1" in
 config-active) test -e "$file" || exit 3; cat "$file" ;;
 status) test -e "$file" && test ! -f /run/nfs-status-error ;;
 stop) mv "$file" "$file.off" ;;
 start) if test -e /run/refuse && test "$file" = /run/revival-nfs-read-only.active; then
          test "$(cat /mnt/scenario)" = silent && exit 0
          exit 1
        fi
        if test -e "$file.off"; then mv "$file.off" "$file"; fi ;;
 stop-primary) : ;;
 *) exit 1 ;;
esac
STUB
 chmod 755 "$name"
done
mv /usr/sbin/revival-raid-startup /usr/sbin/fixture-owner
cat >/usr/sbin/revival-raid-startup <<'STUB'
#!/bin/sh
/usr/sbin/fixture-owner "$@" >>/run/stamps 2>&1 || exit 1
echo "$1 $(cut -d' ' -f1 /proc/uptime)" >>/run/stamps
STUB
rm -f /usr/sbin/revival-thermal
printf '#!/bin/sh\ntest "$1" = ready\n' >/usr/sbin/revival-thermal
chmod 755 /usr/sbin/revival-thermal /usr/sbin/revival-raid-startup
mdadm --assemble --readonly "$dev" $parts
uuid=$(mdadm --detail "$dev"|awk '/ UUID :/{print $3}')
fs=$(blkid /dev/md0|sed -n 's/.* UUID="\([^"]*\)".*/\1/p')
test -n "$uuid"
test -n "$fs"
echo "readonly $uuid $fs disk-a disk-b" >"$state/raid-startup"
mdadm --stop "$dev"
echo "$uuid $fs $(cat /proc/sys/kernel/random/boot_id) sdb $(cat /sys/block/sdb/diskseq) sdc $(cat /sys/block/sdc/diskseq)" >"$state/storage-layout-hold"
/usr/sbin/revival-raid-startup resume || { cat /run/stamps; false; }
rm "$state/storage-layout-hold"
if test -f /mnt/write; then
 echo "readwrite $uuid $fs disk-a disk-b" >"$state/raid-write"
 /usr/sbin/revival-raid-read-write enable
fi
if test "$scenario" != idle; then
echo read-only >/run/revival-smb-read-only.active
echo read-only >/run/revival-nfs-read-only.active
fi
cd /tmp
(cd "$data" && sha256sum -c /mnt/payload.sha)
layout=/mnt/layout
$layout status >/run/status
cat /run/status
rev=$(sed -n 's/.*"revision":"\([0-9a-f]*\)".*/\1/p' /run/status)
plan() {
 echo "{\"mode\":\"enable-bbl\",\"revision\":\"$rev\",\"disks\":[]}"|$layout plan
}
if test "$scenario" = clean; then
    mount -o remount,ro "$state"
    if plan; then exit 50; fi
    mount -o remount,rw,nosuid,nodev,noexec "$state"
    # Fill only the disposable state volume.
    dd if=/dev/zero of="$state/pad" bs=256K 2>/dev/null || :
    if plan; then exit 51; fi
    rm "$state/pad"
fi
touch /run/no-state
if plan; then exit 16; fi
rm /run/no-state
if test "$scenario" = sysro; then mount -o remount,ro /sys; fi
plan >/run/ready || { cat /run/ready; false; }
cat /run/ready
id=$(sed -n 's/.*"plan_id":"\([0-9a-f]*\)".*/\1/p' /run/ready)
key=$(sed -n 's/.*"confirmation":"\([0-9a-f]*\)".*/\1/p' /run/ready)
test -n "$id" && test -n "$key"
req="\"plan_id\":\"$id\",\"confirmation\":\"$key\""
case "$scenario" in
    resume|silent) touch /run/refuse ;;
    busy) exec 7<"$data/payload" ;;
    kill)
        mv "$bin/storage-bbl-meta" "$bin/meta-original"
        cat >"$bin/storage-bbl-meta" <<'STUB'
#!/bin/sh
if test "$1" = verify; then
    p=$(sed -n 's/.*"pid":\([0-9]*\).*/\1/p' /var/lib/revival-state/storage-layout-job.json)
    test "$p" -gt 1 && test "$(readlink /proc/$p/exe)" = /mnt/layout || exit 99
    kill -9 "$p" && touch /run/killed
    exit 1
fi
exec /usr/libexec/revival/meta-original "$@"
STUB
        chmod 755 "$bin/storage-bbl-meta" ;;
esac
if echo "{$req}"|$layout commit; then exit 19; fi
echo "{$req,\"backup\":true}"|$layout commit
for i in $(seq 1 140); do
 if test -f /run/killed; then sleep 0.3; break; fi
 cat "$state/storage-layout-job.json"; echo
 grep -Eq '"phase":"(prepared|partial)"' "$state/storage-layout-job.json" && break
 sleep 0.2
done
cat /run/stamps
if test "$scenario" = sysro; then grep -q " /sys sysfs ro" /proc/mounts; fi
cat /proc/mdstat
ls -lR "$state"
if test "$scenario" = kill || test -f /mnt/fault-case; then
    umount "$state"
    mount -t ext4 -o rw,nosuid,nodev,noexec /dev/sdd "$state"
    $layout status >/run/status
    grep -q '"phase":"partial"' /run/status
    test -f "$state/storage-layout-integrity-pending"
    test ! -d /sys/block/md0
    test ! -e /run/revival-smb-read-only.active
    if "$bin/storage-layout-managed" mount "$uuid" "$fs"; then exit 31; fi
    echo '{"bbl_export":true,"part":0}'|$layout inspect >/tmp/chunk
    cat /tmp/chunk|cut -c1-90
    mv "$state/storage-bbl-$id/services" "$state/storage-bbl-$id/original"
    echo bad >"$state/storage-bbl-$id/services"
    if $layout bbl-reconcile; then exit 33; fi
    if echo '{"bbl_export":true,"part":0}'|$layout inspect; then exit 34; fi
    mv "$state/storage-bbl-$id/original" "$state/storage-bbl-$id/services"
    $layout bbl-reconcile >/tmp/verdict || { cat /tmp/verdict; exit 32; }
    if test "$scenario" = kill; then grep -x ready /tmp/verdict; else grep -x mixed /tmp/verdict; fi
    test ! -e "$state/storage-layout-integrity-pending"
    test -e "$state/storage-layout-hold"
    "$bin/storage-layout-managed" mount "$uuid" "$fs"
elif test "$scenario" = resume || test "$scenario" = silent; then
    grep -q '"phase":"partial"' "$state/storage-layout-job.json"
    test -e "$state/storage-layout-resume"
    test ! -e /run/revival-nfs-read-only.active
    rm /run/refuse
    "$bin/storage-layout-managed" bbl-mount "$uuid" "$fs"
elif test "$scenario" = busy; then
    exec 7<&-
    grep -q '"phase":"partial"' "$state/storage-layout-job.json"
    test ! -e "$state/storage-bbl-latest"
    "$bin/storage-bbl-meta" plan /dev/sdb3 /dev/sdc3 - |grep '^legacy '
else
    grep -q '"phase":"prepared"' "$state/storage-layout-job.json"
fi
if echo "{$req,\"backup\":true}"|$layout commit; then exit 20; fi
(cd "$data" && sha256sum -c /mnt/payload.sha)
if test "$scenario" != busy; then
    set +x
    i=0
    while :; do
        printf '{"bbl_export":true,"part":%s}' "$i" | $layout inspect >/tmp/chunk
        echo "EXPORT $(cat /tmp/chunk)"
        n=$(sed -n 's/.*"parts":\([0-9]*\).*/\1/p' /tmp/chunk)
        i=$((i+1))
        test "$i" -lt "$n" || break
    done
    set -x
    $layout status >/run/status
    rev=$(sed -n 's/.*"revision":"\([0-9a-f]*\)".*/\1/p' /run/status)
    plan >/tmp/after
    cat /tmp/after
    if test -f /mnt/fault-case; then
        grep -q '"bbl":"mixed"' /tmp/after
    else
        grep -q '"bbl":"ready"' /tmp/after
    fi
    if grep -q '"confirmation"' /tmp/after; then exit 37; fi
fi
if test "$scenario" = idle; then
    test ! -e /run/revival-smb-read-only.active
    test ! -e /run/revival-nfs-read-only.active
else
    test -e /run/revival-smb-read-only.active
    test -e /run/revival-nfs-read-only.active
fi
test ! -e /run/revival-amule.active
cat /run/stamps
if test "$scenario" = sysro; then grep -q " /sys sysfs ro" /proc/mounts; fi
if test -f /mnt/write; then
 /usr/sbin/revival-raid-read-write status
fi
umount "$data"
mdadm --stop "$dev"
umount "$state"
umount /usr/sbin
umount /etc/init.d
umount "$bin"
