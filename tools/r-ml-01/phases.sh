ctl=/sys/module/md_mod/parameters
stats=/sys/module/raid1/parameters/bstats
umount "$data"
mount -o noatime "$dev" "$data"
echo 200000 > "$md/sync_speed_max"
echo 4 > "$ctl/depth08"
size=$(cat /sys/block/md0/size)
echo SIZE "$size"
while read -r kind r w mask;do
    echo CELL "$kind" "$r" "$w" "$mask"
    echo "$mask" > "$ctl/mlmask"
    echo $((size-130944)) > "$md/sync_min"
    echo 0 > "$stats"
    ./worker "$kind" "$r" "$w"
    echo STATES $(cat "$ctl/mlstate")
    echo YIELDS $(cat "$ctl/ny08")
done < plan
echo 0 > "$ctl/mlmask"
echo system > "$md/sync_speed_max"
umount "$data"
mount -o ro,noload "$dev" "$data"
