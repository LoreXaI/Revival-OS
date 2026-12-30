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
case $order in
    wide) sizes="0 64 128 256 512";;
    rev) sizes="0 512 256 128 64";;
    mini) sizes="0 64 256";;
 up) sizes="0 64 128 256 512 1024";;
 down) sizes="0 1024 512 256 128 64";;
 focus) sizes="0 64 256";;
 back) sizes="0 256 64";;
 *) exit 2;;
esac
for size in $sizes; do
    test "$(cat "$ctrl/threads")" = 0
    echo "BEFORE $size $(cat "$block")"
    if test "$size" -ne 0; then echo $((size*1024)) > "$block"; fi
    rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
    test "$(cat "$ctrl/threads")" = 2
    val=$(cat "$block")
    echo "LIVE $size $val"
    if test "$size" = 0; then orig=$val; else test "$val" = "$((size*1024))"; fi
    if (echo 16384 > "$block") 2>/dev/null; then exit 3; fi
    test "$val" = "$(cat "$block")"
    /sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
    grep ' /tmp/nfs-read ' /proc/mounts
    sync
    echo 3 > /proc/sys/vm/drop_caches
    if test "$suite" = streambig && test "$size" != 0; then
        mark
        ./probe /tmp/nfs-read/big stream
        mark
    elif test "$suite" = seq; then
        mark
        ./probe /tmp/nfs-read/payload cold
        mark
        ./probe /tmp/nfs-read/payload seq
        mark
        ./probe /tmp/nfs-read/payload hot
        mark
    elif test "$suite" = duo; then
    # Both files share the same MD queue. Global counters overlap by design.
    echo 3 > /proc/sys/vm/drop_caches
    ./probe /tmp/nfs-read/payload peer1 >/tmp/one &
    first=$!
    ./probe /tmp/nfs-read/other peer2 >/tmp/two &
    second=$!
    wait "$first"
    wait "$second"
    cat /tmp/one /tmp/two
    else
        mark
        ./probe /tmp/nfs-read/payload cold
        mark
        ./probe /tmp/nfs-read/payload hot
        mark
    fi
    grep -E 'READ:|WRITE:|FSINFO:|bytes:' /proc/self/mountstats || :
    if (echo x > /tmp/nfs-read/fail) 2>/dev/null; then exit 4; fi
    umount /tmp/nfs-read
    rpc.nfsd 0
    test "$(cat "$ctrl/threads")" = 0
    echo "STOPPED $size $(cat "$block")"
done
if test "$suite" = write; then
# Synthetic writable filesystem only. Preserve data on official fixture.
test "$dev" = /dev/md0
grep -qw opt01.synthetic=1 /proc/cmdline
exportfs -au
exportfs -f
umount "$data"
mount -o noatime "$dev" "$data"
mkdir "$data/writable"
chown 65534:65534 "$data/writable"
chmod 700 "$data/writable"
printf '%s\n' '/tmp/data 127.0.0.1(rw,sync,secure,root_squash,all_squash,anonuid=65534,anongid=65534,no_subtree_check,fsid=43)' > /etc/exports
exportfs -r
for size in 64 256; do
    echo $((size*1024)) > "$block"
    rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
    /sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,rw
    grep ' /tmp/nfs-read ' /proc/mounts
    if (echo x > /tmp/nfs-read/fail) 2>/dev/null; then exit 5; fi
    grep '^proc3 ' /proc/net/rpc/nfsd
    dd if=/mnt/payload of="/tmp/nfs-read/writable/a$size" bs=65536 conv=fsync
    grep '^proc3 ' /proc/net/rpc/nfsd
    test "$(stat -c '%u:%g' "/tmp/nfs-read/writable/a$size")" = 65534:65534
    grep -E 'WRITE:|COMMIT:' /proc/self/mountstats || :
    umount /tmp/nfs-read
    rpc.nfsd 0
    sync
    echo 3 > /proc/sys/vm/drop_caches
    cmp "/tmp/data/writable/a$size" /mnt/payload
    echo "WRITE-OK $size"
done
fi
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
