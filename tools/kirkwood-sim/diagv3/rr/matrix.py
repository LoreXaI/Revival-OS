"""Run a cold, crossed check on private ARM926 images only."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess as sp
import sys


def main(work, candidate, images, qemu, kernel, cc):
    os.umask(0o077)
    root=Path(__file__).resolve().parents[1]
    work.mkdir(mode=0o700)
    shutil.copyfile(root/'ra/guest.py',work/'guest.py')
    s=(root/'ra/fixture.c').read_text()
    tag='    if(!strcmp(argv[1],"guard"))'
    if s.count(tag)!=1:
        raise ValueError('fixture')
    (work/'fixture.c').write_text(s.replace(tag,'''    if(!strcmp(argv[1],"native") || !strcmp(argv[1],"stream")){
        int on=!strcmp(argv[1],"stream");
        if(on) OK(cmd(1,fd)==8);
        scan(fd,0,32*M);
        state(on);
        if(on){ OK(status[3] && cmd(0,0)==8); state(0); }
        OK(!close(fd) && !close(ctl));
        printf("DATA32 %s OK\\n",argv[1]);
        return 0;
    }
'''+tag))
    s=(root/'ra/guest.sh').read_text()
    s=s[:s.index('for mode in guard')]
    s=s.replace('mdadm --create','''for d in sdb sdc; do
    echo 1 > /sys/block/$d/queue/rotational
    grep -qx 1 /sys/block/$d/queue/rotational
done
mdadm --create''')
    s+='''sel=/sys/module/raid1/parameters/read_region_kb
grep -qx 0 "$sel"
run_one(){
    sync
    echo 3 > /proc/sys/vm/drop_caches
    echo "$1" > "$ra"
    echo "$2" > "$sel"
    grep -qx "$1" "$ra"
    grep -qx "$2" "$sel"
    echo "MATRIX $1 $2 $3"
    for d in sdb sdc; do echo "PRE $d $(cat /sys/block/$d/stat)"; done
    /mnt/fixture "$3"
    sleep 0.1
    for d in sdb sdc; do echo "POST $d $(cat /sys/block/$d/stat)"; done
    echo 0 > "$sel"
    grep -qx 0 "$sel"
}
run_one 128 0 native
run_one 128 4096 native
run_one 128 4096 stream
run_one 128 0 stream
run_one 512 0 native
run_one 1024 0 native
run_one 1024 4096 native
run_one 8192 0 native
run_one 8192 4096 native
run_one 128 0 native
echo "$old" > "$ra"
umount /tmp/data
mdadm --stop /dev/md0
echo PASS-MATRIX
'''
    (work/'guest.sh').write_text(s)
    print('kernel',hashlib.sha256(kernel.read_bytes()).hexdigest())
    sp.run([sys.executable,'-B',work/'guest.py',candidate,images,qemu,kernel,cc,work/'run'],check=True)


if __name__=='__main__':
    main(*[Path(k).absolute() for k in sys.argv[1:]])
