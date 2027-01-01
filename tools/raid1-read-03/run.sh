grep -qw opt01.synthetic=1 /proc/cmdline
test "$dev" = /dev/md0 && test "$data" = /tmp/data
for m in sunrpc grace lockd nfsd nfs nfsv3; do
    insmod /mnt/$m.ko
    test -d /sys/module/$m
done
umount "$data"
mount -o noatime "$dev" "$data"
ra=/sys/block/md0/queue/read_ahead_kb
old=$(cat "$ra")
echo 128 > "$ra"
test "$(cat "$ra")" = 128
/mnt/probe seed
chmod 644 /tmp/data/big
run_dose() {
    echo "$3" >"$ra"
    sync
    echo 3 >/proc/sys/vm/drop_caches
    test "$(cat "$ra")" = "$3"
    if test "$1" = nfs; then grep "READ:" /proc/self/mountstats || echo READ-INITIAL-EMPTY; fi
    echo "BEGIN $*"
    grep '^cpu ' /proc/stat
    for m in sdb sdc; do cat "/sys/block/$m/stat"; done
    /mnt/probe "$@"
    sleep 0.1
    for m in sdb sdc; do cat "/sys/block/$m/stat"; done
    grep '^cpu ' /proc/stat
    echo "END $*"
    if test "$1" = nfs; then grep "READ:" /proc/self/mountstats || echo READ-INITIAL-EMPTY; fi
}
@LOCAL@
echo 128 >"$ra"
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
set -x

rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
orig=$(cat "$block")
rpc.nfsd 0
sleep 0.3
echo 262144 > "$block"
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
test "$(cat "$ctrl/threads")" = 2
test "$(cat "$block")" = 262144
/sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
grep ' /tmp/nfs-read ' /proc/mounts |grep 'rsize=262144'
set +x
sync
echo 3 >/proc/sys/vm/drop_caches
cat "$ctrl/filecache" || :
grep MemTotal /proc/meminfo
cat /sys/block/md0/size
@NFS@
cat "$ctrl/filecache" || :
grep 'READ:' /proc/self/mountstats
umount /tmp/nfs-read
rpc.nfsd 0
sleep 0.3
echo "$orig" > "$block"
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
test "$(cat "$block")" = "$orig"
echo "RESTORED $orig"
rpc.nfsd 0
sleep 0.3
killall -q rpc.mountd
exportfs -au
exportfs -f
sh /usr/lib/revival/manual-init/S30rpcbind stop
umount /var/lib
umount /etc

echo "$old" > "$ra"
test "$(cat "$ra")" = "$old"
echo "RA-RESTORED $old"
sync
umount "$data"
mount -o ro,noload "$dev" "$data"
echo PASS-READ03
