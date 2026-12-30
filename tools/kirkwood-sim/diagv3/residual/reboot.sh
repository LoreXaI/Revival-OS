test "$mode" = fault0
test "$metadata" = 1.0
test "$dev" = /dev/md0
side=sdb; peer=sdc; block=4096
sel=/sys/module/raid1/parameters/read_region_kb
grep -qx 0 "$sel"
if grep -qw residual.boot=2 /proc/cmdline; then replacement=sdd; else replacement=sde; fi
parts="/dev/sdc3 /dev/${replacement}3"
examine restart "$replacement"
mdadm --assemble --readonly --run "$dev" $parts
state reboot-ro
ra=/sys/block/md0/queue/read_ahead_kb
orig=$(cat "$ra")
echo 0 > "$ra"
dd if=payload of=/tmp/reference bs=4096 count=1
readback
mdadm --readwrite "$dev"
wait_done
sleep 0.3
echo 4096 > "$sel"
grep -qx 4096 "$sel"
state reboot-rw
readback
