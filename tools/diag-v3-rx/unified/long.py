"""Generate just the 264 MiB bridge in a fresh disposable ARM926 guest."""
from pathlib import Path
import sys
base=Path(sys.argv[1])
import os
assert base.resolve().parent in (Path(os.environ['U']).resolve(), Path(os.environ['F']).resolve() / 'one') and not (base/'run').exists()
s=(base/'guest.py').read_text()
assert 'suite in (\'streambig\',\'rabig\') else disk' in s
s=s.replace("suite in ('streambig','rabig') else disk","suite == 'write' else disk")
s=s.replace("suite in ('streambig','rabig') else l.exact","suite == 'write' else l.exact")
s=s.replace('disk(file,324*b.M,parts[:-1]+[(0xfd,2048,640*1024)])',
            'disk(file,6148*b.M,parts[:-1]+[(0xfd,2048,6144*2048)])')
s=s.replace("    orig=g.read_text()", """    orig=g.read_text()
    assert orig.count('opt=--bitmap=none')==1 and 'opt01.synthetic=1' in orig
    orig=orig.replace('opt=--bitmap=none','opt="--bitmap=none --assume-clean"')
    orig=orig.replace('lazy_itable_init=0,lazy_journal_init=0', 'nodiscard,lazy_itable_init=0,lazy_journal_init=0')
    g.write_text(orig)""")
(base/'guest.py').write_text(s)
s=(base/'services.sh').read_text()
s=s[:s.index('touch /tmp/out')]+s[s.index('ifconfig lo'):]
s=s[:s.index('for case_name in equal')]+s[s.index('echo "$old" >'):]
s=s.replace('/mnt/probe nfs','/mnt/probe bridge')
(base/'services.sh').write_text(s)
s=(base/'probe.c').read_text()
s='#define _FILE_OFFSET_BITS 64\n'+s[:s.index('int main(')]
s=s.replace('buf[16384], ref[16384]','buf[32768], ref[32768]').replace('i<16384','i<32768')
s=s[:s.index('static unsigned resident(')]+'''
int main(int argc,char **argv){
    unsigned start=1024*M;
    OK(argc==2 && !access("/mnt/guest.sh",R_OK));
    if(!strcmp(argv[1],"seed")){
        fd=open(PATH,O_CREAT|O_EXCL|O_WRONLY,0644);
        OK(fd>=0 && !ftruncate(fd,5120LL*M));
        for(unsigned i=start;i<start+266*M;i+=sizeof(ref)){
            fill(i); OK(pwrite(fd,ref,sizeof(ref),i)==sizeof(ref));
        }
        OK(!fsync(fd) && !close(fd));
        return 0;
    }
    OK(!strcmp(argv[1],"bridge"));
    fd=open(PATH,O_RDONLY);
    ctl=open(DEVICE,O_RDWR);
    int f=open("/tmp/nfs-read/big",O_RDONLY);
    OK(fd>=0 && ctl>=0 && f>=0 && lseek(f,0,SEEK_END)==5120LL*M);
    state(0); OK(cmd(3,fd)==8);
    scan(f,start,264*M); state(3);
    OK(cmd(0,0)==8); state(0);
    OK(!close(f) && !close(fd) && !close(ctl));
    puts("BRIDGE-264-PASS");
    return 0;
}
'''
(base/'probe.c').write_text(s)
