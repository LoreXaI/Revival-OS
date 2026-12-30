"""Inject real loopback servers behind the fixture's lifecycle launchers."""
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here/'md'))
boot = runpy.run_path(str(here/'md'/'guest.py'))['boot']
os.umask(0o077)
lab, v, p1, output, seed, extra = (Path(s).resolve() for s in sys.argv[1:7])
script = (here/'job.sh').read_text()
script = script.replace('mkfs.ext4 -qF /dev/sdd', '''set +x
sed '/^cfg=/,$d' /mnt/services.sh >/tmp/pre
. /tmp/pre
mkdir -p "$state"
sed -n '/^cfg=/,/^CONF$/p' /mnt/services.sh | sed 's@/tmp/data@/srv/revival/data@g' >/tmp/conf
. /tmp/conf
smb_key=$(head -c 18 /dev/urandom | base64)
test -n "$smb_key"
printf '%s\\n%s\\n' "$smb_key" "$smb_key" | smbpasswd -c "$cfg" -s -a revival
set -x
mkfs.ext4 -qF /dev/sdd''')
script = script.replace('file=/run/', '''set -e
case "$1" in
    stop) echo "QUIESCE ${0##*/} $(cut -d' ' -f1 /proc/uptime)" >>/run/stamps ;;
esac
case "${0##*/}:$1" in
    revival-smb-read-only:start) (cd /tmp && smbd -s /tmp/smb/smb.conf -D); sleep 1 ;;
    revival-smb-read-only:stop) kill "$(cat /tmp/smb/smbd.pid)"; sleep 1 ;;
    revival-nfs-read-only:start)
        mkdir -p /run/nfs
        touch /run/nfs/etab /run/nfs/rmtab
        test -r /proc/fs/nfsd/threads || mount -t nfsd nfsd /proc/fs/nfsd
        start-stop-daemon -S -b -m -p /run/rpcbind.pid -O /run/rpcbind.log -x /usr/sbin/rpcbind -- -f -h 127.0.0.1
        sleep 1
        rpcinfo -t 127.0.0.1 100000 2
        exportfs -i -o ro,sync,secure,root_squash,no_subtree_check,mountpoint 127.0.0.1:/srv/revival/data
        rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
        start-stop-daemon -S -b -m -p /run/rpc.mountd.pid -O /run/rpc.mountd.log -x /usr/sbin/rpc.mountd -- -F -p 20048 -V 3 -u
        sleep 1
        rpcinfo -t 127.0.0.1 100005 3 ;;
    revival-nfs-read-only:status)
        # Real loopback export and daemons. This fixture uses localhost
        # rather than the production LAN configuration and account policy.
        test "$(cat /proc/fs/nfsd/threads)" -gt 0
        rpcinfo -t 127.0.0.1 100005 3
        exportfs -s >/run/check-export
        awk '$1=="/srv/revival/data" && index($2,"127.0.0.1(")==1 &&
             $2~/[(,]ro[,)]/ && $2~/[(,]secure[,)]/ && $2~/[(,]sync[,)]/ &&
             $2~/[(,]root_squash[,)]/ {ok=1} END{exit !(NR==1 && ok)}' /run/check-export ;;
    revival-nfs-read-only:stop)
        exec 2>>/run/stamps
        set -x
        rpc.nfsd 0
        test "$(cat /proc/fs/nfsd/threads)" = 0
        exportfs -u 127.0.0.1:/srv/revival/data
        for proc in rpc.mountd rpcbind; do
            start-stop-daemon -K -q -p "/run/$proc.pid" -x "/usr/sbin/$proc"
            rm "/run/$proc.pid"
        done
        # PID 1 here is an interactive shell waiting for guest.sh.
        # A reparented zombie has no fd or listener. Reject any live owner.
        for n in 1 2 3 4 5; do
            running=0
            for pid in $(pidof rpcbind rpc.mountd rpc.statd || :); do
                line=$(cat "/proc/$pid/stat" 2>/dev/null) || continue
                case "$line" in *") Z "*) ;; *) running=1 ;; esac
            done
            test "$running" = 1 || break
            sleep 1
        done
        test "$running" = 0 ;;
esac
case "$1" in
    start) echo "AVAILABLE ${0##*/} $(cut -d' ' -f1 /proc/uptime)" >>/run/stamps ;;
esac
file=/run/''')
script = script.replace('cd /tmp\n(cd "$data"', '''cd /tmp
chmod 644 "$data/payload"
smb=/usr/sbin/revival-smb-read-only
nfs=/usr/sbin/revival-nfs-read-only
deliver() {
    set +x
    smbclient -s /dev/null //127.0.0.1/fixture -U "revival%$smb_key" --client-protection=encrypt -c 'get payload /tmp/transfer'
    set -x
    cmp /mnt/payload /tmp/transfer
    rm /tmp/transfer
    echo "DELIVERY SMB311 $1"
    /sbin/mount.nfs 127.0.0.1:/srv/revival/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
    cp /tmp/nfs-read/payload /tmp/transfer
    cmp /mnt/payload /tmp/transfer
    rm /tmp/transfer
    echo "DELIVERY NFS3 $1"
    umount /tmp/nfs-read
}
"$smb" start
"$nfs" start
deliver before
(cd "$data"''')
script = script.replace('umount "$data"\nmdadm', '''deliver after
"$smb" stop
"$nfs" stop
sleep 2
for f in /proc/[0-9]*/exe; do
    target=$(readlink "$f" || :)
    case "$target" in /usr/sbin/*) echo "HELD $target" ;; esac
done
umount "$data"
mdadm''')
if len(sys.argv)==8:
    if sys.argv[7]!='active':
        raise ValueError('active')
    script = script.replace('if echo "{$req}"', r'''/sbin/mount.nfs 127.0.0.1:/srv/revival/data /tmp/nfs-read -o vers=3,tcp,nolock,ro,soft,timeo=4,retrans=1,rsize=4096
    hold_reader() {
        dd bs=4096 count=16
        until test -e /run/release; do sleep 0.1; done
        cat
    }
    mkfifo /tmp/f-smb /tmp/f-nfs
    hold_reader </tmp/f-smb >/tmp/in-smb &
    hs=$!
    hold_reader </tmp/f-nfs >/tmp/in-nfs &
    hn=$!
    set +x
    smbclient -s /dev/null //127.0.0.1/fixture -U "revival%$smb_key" --client-protection=encrypt -c 'get payload /tmp/f-smb' >/run/client-log 2>&1 &
    client=$!
    set -x
    while ! test -s /tmp/in-smb; do kill -0 "$client"; sleep 0.1; done
    dd if=/tmp/nfs-read/payload bs=4096 >/tmp/f-nfs &
    reader=$!
    while ! test -s /tmp/in-nfs; do kill -0 "$reader"; sleep 0.1; done
    for name in smb nfs; do
        size=$(stat -c %s "/tmp/in-$name")
        test "$size" -gt 0 && test "$size" -lt 8388608 || exit 60
        echo "INFLIGHT $name $size"
    done
    if echo "{$req}"''').replace('deliver after', '''touch /run/release
    wait "$hs"; wait "$hn"
    for name in smb nfs; do
        pid=$client
        test "$name" = smb || pid=$reader
        result=0
        wait "$pid" || result=$?
        size=$(stat -c %s "/tmp/in-$name")
        test "$size" -gt 0 && test "$size" -le 8388608 || exit 61
        head -c "$size" /mnt/payload >/tmp/ref
        cmp /tmp/ref "/tmp/in-$name"
        test "$size" = 8388608 || test "$result" != 0
        echo "PREFIX $name $size $result"
        rm /tmp/ref "/tmp/in-$name"
    done
    umount /tmp/nfs-read
    deliver after''')
    script = script.replace('for i in $(seq 1 140); do', r'''# Independent CLI instance with exactly the same plan, while the worker holds its locks.
if echo "{$req,\"backup\":true}"|$layout commit >/run/repeated; then exit 65; fi
grep -q 'Altra operazione storage in corso.\|Spegnimento o preparazione storage in corso.' /run/repeated
echo CONCURRENT-REFUSED
for i in $(seq 1 140); do''')
with tempfile.TemporaryDirectory() as work:
    k = Path(work)/'tools'
    shutil.copytree(extra,k)
    (k/'scenario').write_text('services\n')
    (k/'write').touch()
    s = Path(work)/'case.sh'
    s.write_text(script)
    boot(lab,v,p1,output,s,seed,k)
