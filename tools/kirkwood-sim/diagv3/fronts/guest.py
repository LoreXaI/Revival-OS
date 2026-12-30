"""Two cold orders. Reuse the original matrix seed, integrity checks and machine."""
from pathlib import Path
import subprocess as sp
import sys
import os

here=Path(__file__).resolve().parents[1]
pairs=[(128,"single"),(512,"single"),(1024,"single"),(128,"stream"),
       (512,"split"),(1024,"split"),(8192,"single"),(8192,"split")]
arms=[(a,b,c) for a,c in pairs for b in (0,4096)]

def generate(work,reverse):
    work.mkdir(mode=0o700)
    code=(here/'ra/guest.py').read_text()
    line="s=s[:s.index('        for key in')] + s[s.index(\"if __name__==\"):]"
    assert code.count(line)==1
    code=code.replace(line,"s=s.replace(\"('ref','obs','hrlog','hr','ref2')\",'range("+str(len(arms))+")').replace(\"key+'.bin'\",\"str(key)+'.bin'\")")
    (work/'guest.py').write_text(code)
    c=(here/'ra/fixture.c').read_text()
    c=c.replace('#include <errno.h>', '''#include <errno.h>
#include <sys/ioctl.h>
#include <linux/fs.h>
#include <linux/fiemap.h>
#include <time.h>''')
    c=c.replace('OK(!fsync(fd) && !close(fd));',r'''OK(!fsync(fd));
        struct fiemap *fm=calloc(1,sizeof(*fm)+128*sizeof(struct fiemap_extent));
        OK(fm);
        fm->fm_length=40*M; fm->fm_extent_count=128; fm->fm_flags=FIEMAP_FLAG_SYNC;
        OK(!ioctl(fd,FS_IOC_FIEMAP,fm) && fm->fm_mapped_extents);
        for(unsigned j=0;j<fm->fm_mapped_extents;j++){
            struct fiemap_extent *e=fm->fm_extents+j;
            printf("EXT %u %u %u %u\n",(unsigned)(e->fe_logical/512),
                (unsigned)(e->fe_physical/512),(unsigned)(e->fe_length/512),e->fe_flags);
        }
        free(fm); OK(!close(fd));''')
    c=c.replace('    if(!strcmp(argv[1],"guard"))',r'''    if(strcmp(argv[1],"guard")){
        int on=!strcmp(argv[1],"stream");
        int other=open(PATH,O_RDONLY);
        OK(other>=0);
        if(on) OK(cmd(1,fd)==8);
        struct timespec start,stop;
        OK(!clock_gettime(CLOCK_MONOTONIC,&start));
        if(!strcmp(argv[1],"split")){
            for(unsigned i=0;i<16;i++){
                scan(fd,i*M,M);
                scan(other,(16+i)*M,M);
            }
        }else scan(fd,0,32*M);
        OK(!clock_gettime(CLOCK_MONOTONIC,&stop));
        usleep(100000);
        unsigned char vec[10240];
        void *ptr=mmap(NULL,40*M,PROT_READ,MAP_SHARED,fd,0);
        OK(ptr!=MAP_FAILED && !mincore(ptr,40*M,vec) && !munmap(ptr,40*M));
        unsigned used=0,ahead=0;
        for(unsigned i=0;i<10240;i++) if(vec[i]&1){ if(i<8192) used++; else ahead++; }
        state(on);
        if(on){ OK(status[3] && cmd(0,0)==8); state(0); }
        OK(!close(other) && !close(fd) && !close(ctl));
        printf("DATA32 %s %u %u %lld %lld OK\n",argv[1],used,ahead,
            start.tv_sec*1000000000LL+start.tv_nsec,stop.tv_sec*1000000000LL+stop.tv_nsec);
        return 0;
    }
    if(!strcmp(argv[1],"guard"))''')
    (work/'fixture.c').write_text(c)
    s=(here/'ra/guest.sh').read_text().split('for mode in guard')[0]
    s=s.replace('mdadm --create','''for d in sdb sdc; do
    echo 1 > /sys/block/$d/queue/rotational
    grep -qx 1 /sys/block/$d/queue/rotational
done
mkdir /tmp/results
mount /dev/sde /tmp/results
mdadm --create''')
    s+='''sel=/sys/module/raid1/parameters/read_region_kb
grep -qx 0 "$sel"
run_one(){
    sync
    echo 4096 > "$sel"
    for off in 100 1124; do
        dd if=/dev/md0 of=/dev/null iflag=direct bs=4096 count=1 skip=$off
    done
    echo 3 > /proc/sys/vm/drop_caches
    echo "$1" > "$ra"
    echo "$2" > "$sel"
    grep -qx "$1" "$ra"
    grep -qx "$2" "$sel"
    echo "MATRIX $1 $2 $3 $4"
    for d in sdb sdc; do echo "PRE $d $(cat /sys/block/$d/stat)"; done
    echo 1 >/proc/rrfront
    /mnt/fixture "$3"
    cat /proc/rrfront >"/tmp/results/$4.bin"
    for d in sdb sdc; do echo "POST $d $(cat /sys/block/$d/stat)"; done
    echo 0 > "$sel"
    grep -qx 0 "$sel"
}
'''
    order=list(enumerate(arms))
    if reverse:
        order.reverse()
    for i,(md,rr,mode) in order:
        s+=f'run_one {md} {rr} {mode} {i}\n'
    s+='''echo "$old" > "$ra"
umount /tmp/data
mdadm --stop /dev/md0
umount /tmp/results
echo PASS-MATRIX
'''
    (work/'guest.sh').write_text(s)

if __name__=='__main__':
    os.umask(0o077)
    work=Path(sys.argv[1]).absolute()
    generate(work,int(sys.argv[2]))
    sp.run([sys.executable,'-B',work/'guest.py',*sys.argv[3:],work/'run'],check=True)
