set -x
ifconfig lo 127.0.0.1 up
ifconfig eth0 198.18.0.1 netmask 255.255.255.0 up
peer=$(/mnt/ns new)
client() { /mnt/ns "$peer" /bin/busybox "$@"; }
client ifconfig lo 127.0.0.1 up
client ifconfig eth1 198.18.0.2 netmask 255.255.255.0 up
cat /proc/net/dev
client cat /proc/net/dev
client ping -c1 -W2 198.18.0.1
set +x
grep -E 'MemTotal|MemAvailable' /proc/meminfo
cat /proc/sys/net/ipv4/tcp_rmem
cat /proc/sys/net/ipv4/tcp_shrink_window
base=$(cat /proc/net/route)
if test "$1" = nfs || test "$1" = nfsmoke || test "$1" = nfsback; then
for m in sunrpc grace lockd nfsd nfs nfsv3; do
    insmod /mnt/$m.ko
    test -d /sys/module/$m
done
cp -a /etc /tmp/etc
mount -o bind /tmp/etc /etc
mount -t tmpfs tmpfs /var/lib
mkdir -p /run/lock/subsys /run/nfs/sm /run/nfs/sm.bak /tmp/nfs-read /var/lib/nfs /tmp/data
mount -t tmpfs -o size=48m tmpfs /tmp/data
chmod 777 /tmp/data
touch /run/nfs/rmtab
echo '/tmp/data 198.18.0.2(rw,sync,secure,root_squash,all_squash,anonuid=65534,anongid=65534,no_subtree_check,fsid=43)' >/etc/exports
sh /usr/lib/revival/manual-init/S30rpcbind start
ctrl=/proc/fs/nfsd
test -r "$ctrl/versions" || mount -t nfsd nfsd "$ctrl"
exportfs -r
rpc.mountd -p 20048 -V 3 -u
echo 262144 > "$ctrl/max_block_size"
rpc.nfsd -H 198.18.0.1 -V 3 -t -U 2
test "$(cat "$ctrl/threads")" = 2
test "$(cat "$ctrl/max_block_size")" = 262144
/mnt/ns "$peer" /sbin/mount.nfs 198.18.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,rw,port=2049,mountport=20048,mountvers=3,mountproto=tcp,wsize=262144,rsize=262144
grep ' /tmp/nfs-read ' /proc/mounts |grep 'wsize=262144'
dd if=/dev/zero of=/tmp/nfs-read/warm bs=65536 count=4
cmp /tmp/nfs-read/warm /tmp/data/warm
if test "$1" != nfsmoke; then
  order="0 1 0 2 0"
  if test "$1" = nfsback; then order="0 2 0 1 0"; fi
  i=0
  cat /proc/lab_credit
  for m in $order; do
      i=$((i+1))
      echo "$m 65536" >/proc/lab_credit
      echo MODE "$m" "$i"
      grep '^cpu ' /proc/stat
      /mnt/bench nfs "N$m" "$i"
      grep '^cpu ' /proc/stat
      cat /proc/lab_credit
      grep -E '(READ|WRITE|COMMIT):' /proc/self/mountstats
  done
  echo '0 0' >/proc/lab_credit
  cat /proc/lab_credit
fi
grep -E '(READ|WRITE|COMMIT):' /proc/self/mountstats
umount /tmp/nfs-read
rpc.nfsd 0
killall -q rpc.mountd
exportfs -au
sh /usr/lib/revival/manual-init/S30rpcbind stop
umount /tmp/data
else
# tcp doses
txdose() {
    echo BEGIN "$1" 64 0 0 "$2"
    grep '^cpu ' /proc/stat
    grep 'NET_RX:\|NET_TX:' /proc/softirqs
    /mnt/bench tx "$1" "$peer" 64 "$2"
    grep 'NET_RX:\|NET_TX:' /proc/softirqs
    grep '^cpu ' /proc/stat
    echo END "$1"
}
case "$1" in
txwire)
    for i in R I4 I16 L8 A8 T8 T32 R; do
        case $i in I*) /mnt/ns route T "${i#I}";; esac
        txdose "$i" 0
        case $i in I*) /mnt/ns route T 0;; esac
    done
    ;;
txperf|txreverse)
    if test "$1" = txperf; then order="R R T8 R T32 R"; else order="R T32 R T8 R R"; fi
    for i in $order; do txdose "$i" 1; done
    for i in R T32 T8 R; do txdose "$i" 0; done
    ;;
esac
dose() {
    kind=$1
    echo BEGIN "$@"
    if test -r /proc/lab_credit; then cat /proc/lab_credit; fi
    grep '^cpu ' /proc/stat
    grep 'NET_RX:\|NET_TX:' /proc/softirqs
    /mnt/bench "$kind" "$peer" "$2" "$3" "$4" "$5"
    grep 'NET_RX:\|NET_TX:' /proc/softirqs
    grep '^cpu ' /proc/stat
    if test -r /proc/lab_credit; then cat /proc/lab_credit; fi
    echo END "$kind"
}
case "$1" in
pause)
    for i in R C1 C2 R; do dose "$i" 128 0 -100 0; done
    ;;
wire)
    dose R 64 0 0 0
    for v in I8 I16 I32 W64 W128 W192 W256 W512; do
        case $v in I*) type=I; m=${v#I};; W*) type=W; m=$((${v#W} * 1024));; esac
        /mnt/ns route "$type" "$m"
        dose "$v" 64 0 0 0
        /mnt/ns route "$type" 0
        test "$base" = "$(cat /proc/net/route)"
    done
    for i in S B R C1 C2; do dose "$i" 128 0 100 0; done
    dose R 64 1 0 0
    ;;
perf|reverse)
    if test "$1" = perf; then order="R R C1 R C2 R"; else order="R C2 R C1 R R"; fi
    for i in $order; do dose "$i" 128 0 0 1; done
    for i in R C2 R; do dose "$i" 128 0 0 0; done
    dose R 128 1 0 0
    ;;
plain)
    dose R 128 0 0 0
    dose R 128 1 0 0
    dose R 128 0 0 1
    ;;
esac
:
fi
test "$base" = "$(cat /proc/net/route)"
cat /proc/net/dev
client cat /proc/net/dev
kill "$peer"
echo RESTORED
