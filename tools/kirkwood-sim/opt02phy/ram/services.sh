# In disposable guest only, isolated loopback.
grep -qw opt01.synthetic=1 /proc/cmdline || exit 99
test "$dev" = /dev/md0 || exit 99
set -eu
umask 077
ifconfig lo 127.0.0.1 up
cp -a /etc /tmp/etc
mount -o bind /tmp/etc /etc
mount -t tmpfs tmpfs /var/lib
mkdir -p /run/lock/subsys /run/nfs/sm /run/nfs/sm.bak /tmp/nfs-read /var/lib/nfs
touch /run/nfs/rmtab
: >/etc/exports
: > /run/nfs/etab
sh /usr/lib/revival/manual-init/S30rpcbind start
ctrl=/proc/fs/nfsd
test -r "$ctrl/versions" || mount -t nfsd nfsd "$ctrl"
block=$ctrl/max_block_size
test "$(cat "$ctrl/threads")" = 0
test -z "$(exportfs -s)"
if id revival >/dev/null 2>&1; then
    u=$(id -u revival)
    g=$(id -g revival)
else
    u=109
    g=112
    echo SYNTHETIC-ID
fi
test "$u" -gt 0 && test "$g" -gt 0
parent=/tmp/owner
dir=$parent/root
cl=/tmp/nfs-read
mkdir -m 700 "$parent"
mkdir -m 700 "$dir"
mount -t tmpfs -o size=48m,nr_inodes=16,nosuid,nodev,noexec,mode=0550,uid=0,gid="$g" tmpfs "$dir"
grep ' /tmp/owner/root ' /proc/mounts
echo "IDENTITY $u $g"
test "$(stat -c '%u:%g:%a' "$parent")" = 0:0:700
test "$(stat -c '%u:%g:%a' "$dir")" = "0:$g:550"
(cd "$dir"; /mnt/probe prepare)
chown "0:$g" "$dir/in"
chmod 0440 "$dir/in"
touch "$dir/out"
chown "$u:$g" "$dir/out"
chmod 0600 "$dir/out"
test "$(stat -c '%u:%g:%a' "$dir/in")" = "0:$g:440"
test "$(stat -c '%u:%g:%a' "$dir/out")" = "$u:$g:600"
ino=$(stat -c %i "$dir/out")
start_n() {
    rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
    test "$(cat "$ctrl/threads")" = 2
}
set -x
exportfs -i -o "rw,sync,secure,root_squash,all_squash,anonuid=$u,anongid=$g,no_subtree_check,mountpoint,fsid=43" "127.0.0.1:$dir"
exportfs -s
rpc.mountd -p 20048 -V 3 -u
start_n
orig=$(cat "$block")
test "$orig" = 32768
rpc.nfsd 0
echo "BASE $orig"
restore_n() {
    test "$(cat "$ctrl/threads")" = 0 || return 1
    echo "$orig" >"$block" || return 1
    start_n || return 1
    test "$(cat "$block")" = "$orig" || return 1
    rpc.nfsd 0 || return 1
    test "$(cat "$ctrl/threads")" = 0 || return 1
    echo "RETURN $orig"
}
for arm in 64 256 512; do
    test "$(cat "$ctrl/threads")" = 0
    echo $((arm*1024)) > "$block"
    start_n
    test "$(cat "$block")" = "$((arm*1024))"
    echo "RAM $arm"
    if (echo 16384 >"$block") 2>/dev/null; then exit 3; fi
    : >"$dir/out"
    /sbin/mount.nfs "127.0.0.1:$dir" "$cl" -o vers=3,tcp,nolock,rw,sec=sys,nosuid,nodev,noexec
    grep ' /tmp/nfs-read ' /proc/mounts
    (cd "$cl"; /mnt/probe read; /mnt/probe send; /mnt/probe verify)
    grep -E 'READ:|WRITE:|COMMIT:|FSINFO:|CREATE:' /proc/self/mountstats
    umount "$cl"
    rpc.nfsd 0
    test "$(stat -c %i "$dir/out")" = "$ino"
    test ! -e "$dir/missing"
    (cd "$dir"; /mnt/probe verify)
    echo "VERIFIED-RAM $arm"
done
restore_n
# An additional controlled refusal at a running instance.
echo 262144 >"$block"
start_n
if (echo 524288 >"$block") 2>/dev/null; then exit 5; fi
test "$(cat "$block")" = 262144
rpc.nfsd 0
echo VETO-BUSY
restore_n
killall -q rpc.mountd
exportfs -u "127.0.0.1:$dir"
exportfs -f
test -z "$(exportfs -s)"
sh /usr/lib/revival/manual-init/S30rpcbind stop
umount "$dir"
rmdir "$dir" "$parent"
umount /var/lib
umount /etc
echo RAM-CLOSED
