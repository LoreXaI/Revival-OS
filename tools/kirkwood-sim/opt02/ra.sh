# Read only in the disposable ARM926 guest launched by guest.py.
grep -qw opt01.synthetic=1 /proc/cmdline
mark() {
    if test -r /proc/opt02_pipe; then cat /proc/opt02_pipe; fi
}
ifconfig lo 127.0.0.1 up
cp -a /etc /tmp/etc
mount -o bind /tmp/etc /etc
mount -t tmpfs tmpfs /var/lib
mkdir -p /run/lock/subsys /run/nfs/sm /run/nfs/sm.bak /tmp/nfs-read /var/lib/nfs
touch /run/nfs/rmtab
printf '%s\n' '/tmp/data 127.0.0.1(ro,sync,secure,root_squash,all_squash,anonuid=65534,anongid=65534,no_subtree_check,fsid=43)' > /etc/exports
sh /usr/lib/revival/manual-init/S30rpcbind start
ctrl=/proc/fs/nfsd
test -r "$ctrl/versions" || mount -t nfsd nfsd "$ctrl"
block=$ctrl/max_block_size
echo "START $(cat "$block") $(cat "$ctrl/threads")"
exportfs -r
rpc.mountd -p 20048 -V 3 -u
ra=/sys/block/md0/queue/read_ahead_kb
test "$dev" = /dev/md0 && test -w "$ra"
initial=$(cat "$ra")
echo "RA-INITIAL $initial"
case '@ORDER@' in
    ac) sequence='128 256';;
    ca) sequence='256 128';;
    *) exit 2;;
esac
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
orig=$(cat "$block")
rpc.nfsd 0
for window in $sequence; do
    test "$(cat "$ctrl/threads")" = 0
    echo "$window" > "$ra"
    echo 262144 > "$block"
    rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
    test "$(cat "$ctrl/threads")" = 2
    test "$(cat "$ra")" = "$window"
    echo "RA $(cat "$ra")"
    echo "LIVE 256 $(cat "$block")"
    /sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
    grep ' /tmp/nfs-read ' /proc/mounts
    for workload in cold stream pair; do
        sync
        echo 3 > /proc/sys/vm/drop_caches
        test "$(cat "$ra")" = "$window"
        cat /proc/interrupts
        mark
        case "$workload" in
            cold) ./probe /tmp/nfs-read/payload cold;;
            stream) ./probe /tmp/nfs-read/big stream;;
            pair)
                ./probe /tmp/nfs-read/payload peer1 >/tmp/one &
                first=$!
                ./peer /tmp/nfs-read/other peer2 >/tmp/two &
                second=$!
                wait "$first"
                wait "$second"
                cat /tmp/one /tmp/two;;
        esac
        mark
        cat /proc/interrupts
    done
    grep -E 'READ:|FSINFO:|bytes:' /proc/self/mountstats || :
    umount /tmp/nfs-read
    rpc.nfsd 0
    test "$(cat "$ctrl/threads")" = 0
    echo "STOPPED 256 $(cat "$block")"
done
echo "$initial" > "$ra"
test "$(cat "$ra")" = "$initial"
echo "RA-RESTORED $initial"
echo "$orig" > "$block"
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
test "$(cat "$block")" = "$orig"
echo "RESTORED $orig"
rpc.nfsd 0
killall -q rpc.mountd
exportfs -au
exportfs -f
sh /usr/lib/revival/manual-init/S30rpcbind stop
umount /var/lib
umount /etc
