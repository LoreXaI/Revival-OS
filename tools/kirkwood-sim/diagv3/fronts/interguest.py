"""Same cold readers as guest.py, alternating only the grant submission order."""
from pathlib import Path
import os
import subprocess as sp
import sys
import guest

NATIVE=[(*a,0) for a in guest.arms]
MATRIX=[(128,0,"stream",j) for j in (0,1,2,3,4)]+[
    (128,4096,"stream",0),(512,0,"single",0),(1024,0,"single",0),
    (1024,4096,"single",0),(128,4096,"stream",2)]
CUT=[(128,0,"stream",j) for j in (0,1,2,3,4)]+[(128,4096,"stream",0)]

def generate(work,reverse,fixture):
    # A quiet filesystem avoids delayed ext4 initialisation between the two primes.
    quiet=fixture.startswith('quiet-')
    fixture=fixture.removeprefix('quiet-')
    cut=fixture=='cut'
    arms=CUT if cut else (NATIVE if fixture=="native" else MATRIX)
    guest.arms=[r[:3] for r in arms]
    guest.generate(work,reverse)
    f=work/'fixture.c'
    c=f.read_text()
    c=c.replace('static void scan(',r'''static unsigned int lat[512],count;
static unsigned long long global_ticks(void){
    unsigned long long u,n,s,idle,wait,irq,soft;
    FILE *p=fopen("/proc/stat","r");
    OK(p && fscanf(p,"cpu %llu %llu %llu %llu %llu %llu %llu",&u,&n,&s,&idle,&wait,&irq,&soft)==7);
    OK(!fclose(p));
    return u+n+s+irq+soft;
}
static unsigned long long ns(clockid_t id){
    struct timespec t;
    OK(!clock_gettime(id,&t));
    return t.tv_sec*1000000000ULL+t.tv_nsec;
}
static void scan(''')
    c=c.replace('        fill(p);','''        fill(p);
        unsigned long long before=ns(CLOCK_MONOTONIC);''')
    c=c.replace('==sizeof(buf) && !memcmp(buf,ref,sizeof(buf)));','''==sizeof(buf));
        OK(count<512);
        lat[count++]=(ns(CLOCK_MONOTONIC)-before)/1000;
        OK(!memcmp(buf,ref,sizeof(buf)));''')
    c=c.replace('struct timespec start,stop;', '''struct timespec start,stop;
        unsigned long long ticks=global_ticks(), cpu=ns(CLOCK_PROCESS_CPUTIME_ID);''')
    c=c.replace('        usleep(100000);',r'''        cpu=ns(CLOCK_PROCESS_CPUTIME_ID)-cpu;
        ticks=global_ticks()-ticks;
        usleep(100000);
        printf("COST %llu %llu %u\n",ticks,cpu,count);
        for(unsigned j=0;j<count;j+=16){
            printf("LAT");
            for(unsigned k=j;k<count && k<j+16;k++)printf(" %u",lat[k]);
            printf("\n");
        }''')
    if cut:
        c=c.replace('}else scan(fd,0,32*M);','}else scan(fd,0,16*M+256*1024);')
        c=c.replace('if(i<8192)','if(i<4160)')
    if fixture=='frag':
        c=c.replace('OK(fd>=0);','''OK(fd>=0);
        int spacer=open(PATH ".pad",O_CREAT|O_RDWR|O_EXCL,0600);
        OK(spacer>=0);
        for(unsigned j=0;j<40;j++){
            OK(!posix_fallocate(fd,j*M,M));
            OK(!posix_fallocate(spacer,j*M/4,M/4));
        }
        OK(!fsync(spacer) && !close(spacer));''',1)
    f.write_text(c)
    p=work/'guest.sh'
    sh=p.read_text().replace('mount /dev/md0','mount -o noatime /dev/md0')
    sh=sh.replace('sel=/sys','''order=/sys/module/readahead/parameters/v3_order
grep -qx 0 "$order"
sel=/sys''')
    sh=sh.replace('    sync','''    echo "$5" > "$order"
    grep -qx "$5" "$order"
    sync''')
    sh=sh.replace('    /mnt/fixture "$3"', '''    echo "ORDER $5"
    /mnt/fixture "$3"''')
    sh=sh.replace('    echo 0 > "$sel"','''    echo 0 > "$order"
    grep -qx 0 "$order"
    echo 0 > "$sel"''')
    for i,(md,rr,mode,j) in enumerate(arms):
        key=f'run_one {md} {rr} {mode} {i}\n'
        assert sh.count(key)==1
        sh=sh.replace(key,key[:-1]+f' {j}\n')
    if quiet:
        sh=sh.replace('mkfs.ext4 -q', 'mkfs.ext4 -q -E lazy_itable_init=0,lazy_journal_init=0')
        sh=sh.replace('/mnt/fixture seed','/mnt/fixture seed\nsync\nmount -o remount,ro /dev/md0 /tmp/data')
    if quiet:
        # Prime the filesystem only, before setting the two virtual heads.
        sh=sh.replace('    echo 3 > /proc/sys/vm/drop_caches\n','')
        sh=sh.replace('    echo 4096 > "$sel"', '''    echo 3 > /proc/sys/vm/drop_caches
    test -s /tmp/data/big
    echo 4096 > "$sel"''')
        sh=sh.replace('    echo 3 > /proc/sys/vm/drop_caches', '    echo 1 > /proc/sys/vm/drop_caches')
        sh=sh.replace('mount -o remount,ro /dev/md0 /tmp/data', '''mount -o remount,ro /dev/md0 /tmp/data
    /mnt/fixture single
    sync
    sleep 0.5
    echo clean > /sys/block/md0/md/array_state || grep -qx clean /sys/block/md0/md/array_state''')
    p.write_text(sh)

if __name__=='__main__':
    os.umask(0o077)
    work=Path(sys.argv[1]).absolute()
    assert sys.argv[3].removeprefix("quiet-") in ('regular','cut','frag','native')
    generate(work,int(sys.argv[2]),sys.argv[3])
    sp.run([sys.executable,'-B',work/'guest.py',*sys.argv[4:],work/'run'],check=True)
