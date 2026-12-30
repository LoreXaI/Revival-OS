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
order='@ORDER@'
suite='@SUITE@'
test "$dev" = /dev/md0
case $order in
 up) sizes='64 256 512 256ra 512ra locked';;
 down) sizes='locked 512ra 256ra 512 256 64';;
 *) exit 2;;
esac
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
orig=$(cat "$block")
test "$orig" = 32768
rpc.nfsd 0
ra=/sys/block/md0/queue/read_ahead_kb
initial=$(cat "$ra")
test "$initial" = 128
enter() {
    size=$1
    case "$size" in *ra) size=${size%ra}; window=256;; *) window=128;; esac
    echo "$window" > "$ra"
    test "$(cat "$ra")" = "$window"
    echo "RA $window"
    extra=''
    if test "$size" = locked; then
        size=512
        extra=',rsize=65536,wsize=65536'
    fi
    test "$(cat "$ctrl/threads")" = 0
    echo $((size*1024)) > "$block"
    rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
    test "$(cat "$ctrl/threads")" = 2
    test "$(cat "$block")" = "$((size*1024))"
    if (echo 16384 >"$block") 2>/dev/null; then exit 3; fi
    /sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o "vers=3,tcp,nolock,$2$extra"
    echo "TEST $1 $2 $(cat "$block")"
    grep ' /tmp/nfs-read ' /proc/mounts
    if (echo x > /tmp/nfs-read/fail) 2>/dev/null; then exit 4; fi
    sync
    echo 3 > /proc/sys/vm/drop_caches
}
stats() {
    grep -E 'READ:|WRITE:|COMMIT:|FSINFO:|bytes:' /proc/self/mountstats
}
leave() {
    stats
    umount /tmp/nfs-read
    rpc.nfsd 0
    test "$(cat "$ctrl/threads")" = 0
    test "$(cat "$block")" = "$((size*1024))"
}
for arm in $sizes; do
    enter "$arm" ro
    ./probe /tmp/nfs-read/payload RX
    ./probe /tmp/nfs-read/payload RH
    leave
done
exportfs -au
exportfs -f
umount "$data"
mount -o noatime "$dev" "$data"
mkdir "$data/writable"
chown 65534:65534 "$data/writable"
chmod 755 "$data/writable"
printf '%s\n' '/tmp/data 127.0.0.1(rw,sync,secure,root_squash,all_squash,anonuid=65534,anongid=65534,no_subtree_check,fsid=43)' > /etc/exports
exportfs -r
head -c 8388595 payload > /tmp/odd
dd if=/dev/zero of=/tmp/odd bs=4095 count=1 conv=notrunc
for arm in $sizes; do
    enter "$arm" rw
    ./probe /tmp/nfs-read/writable/odd WX
    stats
    sync
    echo 3 > /proc/sys/vm/drop_caches
    grep '^proc3 ' /proc/net/rpc/nfsd
    ./probe /tmp/nfs-read/payload RD > /tmp/rd &
    rp=$!
    ./probe /tmp/nfs-read/writable/full WR > /tmp/wr &
    wp=$!
    wait "$rp"
    wait "$wp"
    grep '^proc3 ' /proc/net/rpc/nfsd
    cat /tmp/rd /tmp/wr
    test "$(stat -c '%u:%g' /tmp/nfs-read/writable/full)" = 65534:65534
    leave
    sync
    echo 3 > /proc/sys/vm/drop_caches
    cmp /tmp/data/writable/odd /tmp/odd
    cmp /tmp/data/writable/full /mnt/payload
    echo "WRITE-OK $arm"
    rm /tmp/data/writable/odd /tmp/data/writable/full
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
