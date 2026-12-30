"""Generate new isolated fixture from guest.py plus the original N256 setup."""
from pathlib import Path
import sys
import shutil
here=Path(__file__).resolve().parent
sim=Path(sys.argv[1])
out=Path(sys.argv[2])
out.mkdir(mode=0o700)
shutil.copyfile(here/'guest.py',out/'guest.py')
s=(here/'fixture.c').read_text()
s=s.replace('if(!strcmp(argv[1],"guard")){','''if(!strcmp(argv[1],"nfs")){
        OK(cmd(1,fd)==8);
        int f=open("/tmp/nfs-read/big",O_RDONLY); OK(f>=0);
        scan(f,0,16*M); state(1);
        scan(f,16*M,20*M); state(1);
        OK(status[2]>0 && cmd(0,0)==8); state(0);
        scan(f,36*M,4*M); close(f);
    }else if(!strcmp(argv[1],"guard")){''')
(out/'fixture.c').write_text(s)
orig=(here/'guest.sh').read_text()
setup=(sim/'opt02/ra.sh').read_text()
s=orig.split('for mode in guard')[0]+"""
chmod 755 /tmp/data
chmod 644 /tmp/data/big
dev=/dev/md0
"""+setup[setup.index('ifconfig lo'):setup.index("case '@ORDER@'")]+"""
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
orig=$(cat "$block")
rpc.nfsd 0
echo 262144 > "$block"
rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
test "$(cat "$ctrl/threads")" = 2
test "$(cat "$block")" = 262144
/sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
grep ' /tmp/nfs-read ' /proc/mounts |grep 'rsize=262144'
sync
echo 3 >/proc/sys/vm/drop_caches
cat "$ctrl/filecache" || :
/mnt/fixture nfs
cat "$ctrl/filecache" || :
grep 'READ:' /proc/self/mountstats
umount /tmp/nfs-read
rpc.nfsd 0
"""+setup[setup.index('echo "$orig" > "$block"'):]+'\n'+orig[orig.index('echo "$old"'):]
(out/'guest.sh').write_text(s)
