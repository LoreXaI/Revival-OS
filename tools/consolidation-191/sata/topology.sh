# Synthetic only. Same block-node double as storage-maintenance/test-scheduler.py.
set -eu
sys=$PWD/sys dev=$PWD/dev array=$PWD/array
driver=$sys/bus/pci/drivers/sata_mv
pci=$sys/devices/pci/0000:01:00.0
mkdir -p "$sys/block" "$dev" "$array/md/rd0" "$driver" "$pci"
ln -s "$driver" "$pci/driver"
echo 0x11ab > "$pci/vendor"
echo 0x7042 > "$pci/device"
sed 's/\[ -b "\$dev\/\${disk##\*\/}" \]/[ -f "$dev\/${disk##*\/}" ]/g' "$1" > topology
. ./topology
bind_disk() {
    d=$1/ata$2/host$3/target1:0:0/1:0:0:0/block/$4
    mkdir -p "$d/$4"3 "$d/queue"
    echo 3 > "$d/$4"3/partition
    echo 1 > "$d/queue/rotational"
    echo in_sync > "$array/md/rd0/state"
    touch "$dev/$4"
    ln -s "$d" "$sys/block/$4"
    ln -sfn "$d/$4"3 "$array/md/rd0/block"
}
reject() {
    if ata_member 0 "$1" >/dev/null; then exit 1; fi
}
bind_disk "$pci" 1 4 sdb
[ "$(ata_member 0 primary)" = "$d" ]
[ "$(ata_member 0 registered)" = "$d" ]
bind_disk "$pci" 5 7 sdab
[ "$(ata_member 0 primary)" = "$d" ]
[ "$(ata_member 0 registered)" = "$d" ]
echo faulty > "$array/md/rd0/state"
reject primary
echo in_sync > "$array/md/rd0/state"
echo 2 > "$d/sdab3/partition"
reject primary
bind_disk "$sys/devices/platform" 2 0 sda
[ "$(ata_member 0 primary)" = "$d" ]
reject registered
bind_disk "$sys/devices/usb1" 3 6 sdx
reject primary
reject registered
echo 'PASS 10 synthetic checks. Primary role accepts an already associated native SATA p3. Registered role requires PCI 7042.'
