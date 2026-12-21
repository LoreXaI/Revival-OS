# Sourced only by /qk-init. The VM has a private hub with just one endpoint.
[ "$$" = 1 ] && [ -f /qk.ko ] && grep -qw qk_idle=1 /proc/cmdline || exit 1
mount -t sysfs sysfs /sys
ip link set eth0 up
ip addr add @QK_ADDR@/24 dev eth0
hostname qkidle
echo 'eth0 @QK_ADDR@ dhcp' >/run/interface
for disk in sdb sdc sdd; do
    [ "$(cat "/sys/block/$disk/size")" = 131072 ]
done
mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --bitmap=none --assume-clean --run /dev/sdb /dev/sdc
mkfs.ext4 -q -F /dev/md0
mkdir -p /srv/revival/data /var/lib/revival-state
mount -t ext4 /dev/md0 /srv/revival/data
mkfs.ext4 -q -F -U "$(cat /etc/revival/state-uuid)" /dev/sdd
mount -t ext4 -o nosuid,nodev,noexec /dev/sdd /var/lib/revival-state
chmod 700 /var/lib/revival-state
echo '9 1 8:0 / / ro - ext4 /dev/sda ro,noload' >/run/state.mount
grep ' /var/lib/revival-state ' /proc/self/mountinfo >>/run/state.mount
umount /sys
mount -t tmpfs tmpfs /sys
mkdir -p /sys/class/net/eth0 /sys/dev/block /sys/devices/qk/usb/block/os/root /sys/devices/qk/usb/block/os/sdd
echo 1 >/sys/class/net/eth0/carrier
ln -s /sys/devices/qk/usb/block/os/root /sys/dev/block/8:0
echo 1 >/sys/devices/qk/usb/block/os/root/partition
echo 2 >/sys/devices/qk/usb/block/os/sdd/partition
echo 8:48 >/sys/devices/qk/usb/block/os/sdd/dev
/usr/sbin/revival-state require
