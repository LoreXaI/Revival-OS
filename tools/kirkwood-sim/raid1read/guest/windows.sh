set +x
watch=/proc/rdwatch
selector=/sys/module/raid1/parameters/read_region_kb
show_limits(){
    for disk in sdb sdc md0; do
        q=/sys/block/$disk/queue
        echo LIMIT "$disk" $(cat "$q/read_ahead_kb" "$q/rotational" "$q/optimal_io_size" "$q/max_sectors_kb" "$q/max_segments")
    done
}
show_limits
b=/sys/block/sdb/queue/read_ahead_kb
c=/sys/block/sdc/queue/read_ahead_kb
ob=$(cat "$b")
oc=$(cat "$c")
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
orig=$(cat "$block")
rpc.nfsd 0
case '@CASE@' in
    native) order="128:128:0 1024:128:0 1024:4096:0 128:4096:0 256:128:0 512:128:0";;
    trace) order="512:128:0 256:128:0 128:4096:0 1024:4096:0 1024:128:0 128:128:0";;
    region) order="128:128:4096 1024:128:4096 8192:128:4096 8192:128:0";;
    control) order="8192:128:0 8192:128:4096 1024:128:4096 128:128:4096";;
esac
for spec in $order; do
    window=${spec%%:*}; rest=${spec#*:}; member=${rest%:*}; rk=${rest#*:}
    if test -w "$selector"; then echo "$rk" > "$selector";test "$(cat "$selector")" = "$rk"; else test "$rk" = 0; fi
    echo "$window" > "$ra"
    echo "$member" > "$b";echo "$member" > "$c"
    test "$(cat "$ra")" = "$window" && test "$(cat "$b")" = "$member" && test "$(cat "$c")" = "$member" || exit 48
    echo PROFILE "$spec"
    show_limits
    echo 262144 > "$block"
    rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
    test "$(cat "$ctrl/threads")" = 2 && test "$(cat "$block")" = 262144 || exit 49
    /sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
    grep ' /tmp/nfs-read ' /proc/mounts |grep 'rsize=262144' >/dev/null
    for workload in stream pair; do
        sync
        echo 3 > /proc/sys/vm/drop_caches
        echo WINDOW "$workload"
        if test -e "$watch"; then echo 1 > "$watch"; fi
        if test "$workload" = stream; then ./probe /tmp/nfs-read/big stream
        else
            ./probe /tmp/nfs-read/payload peer1 >/tmp/one &
            first=$!
            ./peer /tmp/nfs-read/other peer2 >/tmp/two &
            second=$!
            wait "$first"
            wait "$second"
            cat /tmp/one /tmp/two
        fi
        if test -e "$watch"; then cat "$watch"; fi
    done
    grep 'READ:' /proc/self/mountstats
    umount /tmp/nfs-read
    rpc.nfsd 0
    test "$(cat "$ctrl/threads")" = 0
    if test -r /sys/module/raid1/parameters/region_decisions; then echo DECISIONS $(cat /sys/module/raid1/parameters/region_decisions); fi
    echo COMPLETE "$spec"
done
if test -w "$selector"; then echo 0 > "$selector"; test "$(cat "$selector")" = 0; fi
echo "$ob" > "$b";echo "$oc" > "$c"
test "$(cat "$b")" = "$ob" && test "$(cat "$c")" = "$oc" || exit 50
echo MEMBERS-RESTORED "$ob" "$oc"
