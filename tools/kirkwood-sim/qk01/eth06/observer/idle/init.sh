#!/bin/sh
# QK-01 guest only, no physical volumes.
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C HOME=/tmp
[ "$$" = 1 ] && [ -f /qk.ko ] || exit 1
mount -t proc proc /proc
grep -qw qk_idle=1 /proc/cmdline || exit 1
mount -t tmpfs tmpfs /run
. /qk-extras
mount -t tmpfs tmpfs /tmp
mkdir -p /dev/pts /var/lib/revival-state /run/revival-smb /run/revival-observer-service /run/revival-sftp/privsep /run/revival-thermal /run/revival-lcd /run/revival-storage-health /run/samba /run/sshd /var/lib/nfs /var/log/samba /tmp/empty /srv/revival/data
mount -t devpts devpts /dev/pts
ip link set lo up
echo adaptive >/run/revival-thermal/chassis-mode
echo ready >/run/revival-lcd/stage
zone=/sys/class/thermal/thermal_zone0
md=/sys/class/block/md0
mkdir -p "$zone" "$md/md" /sys/dev/block /sys/block
echo kirkwood_thermal > "$zone/type"
echo "$3" > "$zone/temp"
ln -s "$md" /sys/dev/block/9:0
echo 9:0 > "$md/dev"
echo 17 > "$md/diskseq"
echo '0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0' > "$md/stat"
echo 2 > "$md/md/raid_disks"
echo raid1 > "$md/md/level"
echo idle > "$md/md/sync_action"
echo 0 > "$md/md/degraded"
echo 0 > "$md/md/mismatch_cnt"
echo '17 9:0 12345678123456781234567812345678 rw 45' >/run/revival-raid-write.owner
echo '45 1 9:0 / /srv/revival/data rw - ext4 /dev/md0 rw' >/run/md.mount
i=0
for disk in sdx sdy; do
    d=/sys/devices/qk/ata$i/host/block/$disk
    rd=$md/md/rd$i
    mkdir -p "$rd" "$d/${disk}3" "$d/device/power" "$d/queue"
    ln -s "$d/${disk}3" "$rd/block"
    ln -s "$d" "/sys/block/$disk"
    ln -s "$d" "/sys/class/block/$disk"
    echo in_sync >"$rd/state"
    echo 3 >"$d/${disk}3/partition"
    echo 1 >"$d/queue/rotational"
    echo $((i+20)) >"$d/diskseq"
    echo active >"$d/device/power/runtime_status"
    echo naa.112233445566778$i >"$d/device/wwid"
    echo 0 >"$d/device/iotmo_cnt"
    echo 2000000 >"$d/size"
    cat "$md/stat" >"$d/stat"
    mknod "/dev/$disk" b 240 "$i"
    i=$((i+1))
done
printf '0\n0 sdx 20 standby 28 0 -\n1 sdy 21 standby 28 0 -\n' >/run/revival-storage-health/thermal
cat >/run/smb.conf <<'SMB'
[global]
interfaces = eth0
bind interfaces only = yes
smb ports = 445
server min protocol = SMB3
smb encrypt = required
printing = bsd
printcap name = /dev/null
load printers = no
disable spoolss = yes
lock directory = /run/samba
state directory = /run/samba
cache directory = /run/samba
private dir = /run/samba
pid directory = /run/samba
log file = /run/samba.log
SMB
dropbearkey -t ed25519 -f /run/qk-host >/dev/null 2>&1
if [ "$4" != all ]; then
    case "$4" in
        +*) grep "revival-${4#+} " /etc/cron/crontabs/root >/run/cjobs ;;
        -*) grep -v "revival-${4#-} " /etc/cron/crontabs/root >/run/cjobs ;;
        *) exit 2 ;;
    esac
    cat /run/cjobs >/etc/cron/crontabs/root
fi
dd if=/dev/random of=/dev/null bs=1 count=1
date -u -s '2026-01-01 00:04:30' >/dev/null
insmod /qk.ko
exec /qk-run "$1" "$2" >/run/markers
