"""Additional per-file test. Same synthetic guest, no new kernel."""
import sys
import subprocess
from pathlib import Path
out=Path(sys.argv[1])
subprocess.run([sys.executable,'-B',Path(__file__).with_name('prepare.py'),out,'local',sys.argv[2]],check=True)
p=out/'local.c'
s=p.read_text()
a=s.index('    if(will) for')
b=s.index('        fill(i,step);',a)
s=s[:a]+"""    int train=!strcmp(argv[1],"train"), zip=!strcmp(argv[1],"zip");
    unsigned issued=0, batch=will?1:train?4:8;
    for(unsigned i=0;i<limit;i+=step){
        if((will||train||zip) && i%(batch*M)==0){
            unsigned count=i?batch:8;
            if(issued+count*M<=limit){
                for(unsigned j=0;j<count;j++){
                    unsigned index=zip?j/2+(j%2)*4:j;
                    require(posix_fadvise(fd,issued+index*M,M,POSIX_FADV_WILLNEED)==0);
                }
                issued+=count*M;
            }
        }
"""+s[b:]
if sys.argv[3:]==['order']:
    s=s.replace('will||train||zip','will||train||zip||!strcmp(argv[1],"eight")')
p.write_text(s)
p=out/'ra.sh'
s=p.read_text()
a=s.index('for profile in')
b=s.index('; do',a)
profiles=['short:%d:0:64:16'%x for x in (128,512,1024,1024,512,128)]
profiles += [f'{t}:128:{r}:64:264' for t,r in [
    ('will',0),('train',0),('zip',0),('zip',4096),('train',4096),('will',4096)]]
if sys.argv[3:]==['order']:
    profiles=[f'{t}:128:{r}:64:264' for t,r in [
        ('eight',0),('zip',0),('zip',4096),('eight',4096),
        ('eight',4096),('zip',4096),('zip',0),('eight',0)]]
p.write_text(s[:a]+'for profile in '+' '.join(profiles)+s[b:])
