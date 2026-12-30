"""Run both volume hypotheses with unchanged opens. Synthetic Linux only."""
from pathlib import Path
import subprocess
import sys
here=Path(__file__).resolve().parent
out=Path(sys.argv[1])
subprocess.run([sys.executable,'-B',here/'prepare.py',out,sys.argv[2],'up'],check=True)

def replace(text,a,b):
    if text.count(a)!=1: raise ValueError(a)
    return text.replace(a,b)

local=out/'local.c'
c=local.read_text().replace('int main(', 'static int seedmain(')
extra=(here/'probe.inc').read_text().split('int main(')[0]
pid=(here/'pid.inc').read_text()
c+=extra+pid[pid.index('static void showwatch'):pid.index('static int pidtest')]
c+=(here/'volume-test.inc').read_text()+"""
int main(int argc,char **argv){
    require(argc==4 && !access("/mnt/guest.sh",R_OK));
    if(!strcmp(argv[1],"seed")) return seedmain(argc,argv);
    if(!strcmp(argv[1],"live")||!strcmp(argv[1],"bound")||!strcmp(argv[1],"low")||
       !strcmp(argv[1],"eio")||!strcmp(argv[1],"disabled")) return change_bdi(argv[1]);
    return volumes(argv[1]);
}
"""
# Suppress unused helpers by omission.
for a,b in [('static unsigned long long dt','static void check_step')]:
    c=c[:c.index(a)]+c[c.index(b):]
local.write_text(c)

p=out/'probe.c'
s=p.read_text()
s=replace(s,'int main(','''static void phase(unsigned k) {
    char text[1024];
    int fd;
    if(k){
        usleep(150000);
        fd=open("/proc/rdwatch",O_RDONLY);
        if(fd<0) fail("watch");
        int n=read(fd,text,sizeof(text)-1);
        if(n<=0||close(fd)) fail("result");
        text[n]=0;
        fputs(text,stdout);
        FILE *f=fopen("/proc/fs/nfsd/filecache","r");
        if(f) {
            while(fgets(text,sizeof(text),f)) printf("CACHE %s",text);
            fclose(f);
        }
    }
    if(k==3) return;
    printf("PHASE %u\\n",k);
    const char *value=k==0?"10128":k==1?"11024":getenv("LAST");
    fd=open("/proc/rdwatch",O_WRONLY);
    if(!value||fd<0||write(fd,value,5)!=5||close(fd)) fail("set cap");
}
int main(''')
s=replace(s,'for(unsigned j=0;j<33;j++) {','for(unsigned j=0;j<33;j++) { if(!(j%11)) phase(j/11);')
s=replace(s,'get(&z,1);\n        if(read(fd,buf,1)', 'phase(3); get(&z,1);\n        if(read(fd,buf,1)')
p.write_text(s)
p=out/'ra.sh'
s=p.read_text()
p.write_text(s[:s.index('order="')]+"""
test "$initial" = 128
for m in bound low live disabled eio loose trim pause large explicit random noreuse; do
    echo PROFILE "$m"
    sync
    echo 3 >/proc/sys/vm/drop_caches
    /mnt/local "$m" 0 0
    echo COMPLETE "$m"
done
for LAST in 10128 20128; do
    export LAST
    echo PROFILE "nfs$LAST"
    echo 262144 > "$block"
    rpc.nfsd -H 127.0.0.1 -V 3 -t -U 2
    test "$(cat "$ctrl/threads")" = 2 && test "$(cat "$block")" = 262144 || exit 49
    /sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,ro
    grep ' /tmp/nfs-read ' /proc/mounts |grep 'rsize=262144' >/dev/null
    sync
    echo 3 >/proc/sys/vm/drop_caches
    ./probe /tmp/nfs-read/big stream
    grep 'READ:' /proc/self/mountstats
    umount /tmp/nfs-read
    rpc.nfsd 0
    echo COMPLETE "nfs$LAST"
done
"""+s[s.index('if test -w "$selector"; then echo 0'):])
