    grep ' /tmp/nfs-read nfs ' /proc/mounts | grep 'wsize=262144' | grep 'proto=tcp'
    test "$(cat /sys/block/md0/md/dev-sdb3/offset)" = 0
    test "$(cat /sys/block/md0/md/dev-sdc3/offset)" = 0
    test "$(cat /sys/block/md0/size)" = 130944
    # Persist the empty file and its directory before measuring the prefix.
    sync
    echo "CUT-BASE $(stat -c '%u %g %a %s' "$dir/out")"
    (cd "$cl"; /mnt/probe prefix)
    (cd "$dir"; /mnt/probe verify)
    echo "STATS $(cat "$pg"_eligible) $(cat "$pg"_ok) $(cat "$pg"_cache) $(cat "$pg"_error) $(cat "$pg"_noslot)"
    grep -E 'WRITE:|COMMIT:' /proc/self/mountstats
    if test "$b" = 5; then test "$(cat "$pg"_ok)" -gt 0; else test "$(cat "$pg"_ok)" = 0; fi
    test "$(cat "$pg"_error)" = 0
    test "$(cat /sys/block/md0/md/degraded)" = 0
    test "$(cat /sys/block/md0/md/sync_action)" = idle
    cd "$cl"
    exec /mnt/probe tail
done
exit 90
