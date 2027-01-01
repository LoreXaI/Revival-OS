"""Re-use BBL-02's isolated ARM926 fixture with a disposable p2 on the p1 disk."""
from pathlib import Path
import os,sys
here=Path(__file__).resolve().parent
src=here.parent/'raid1-bbl-02/md/guest.py'
sys.path.insert(0,str(src.parent))
env={'__file__':str(src),'__name__':'fixture'}
text=src.read_text()
for old,new in [
 ('2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40','bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'),
 ('size+(2<<20),[(0x83,2048,size//512)]','size+(36<<20),[(0x83,2048,size//512),(0x83,2048+size//512,65536)]'),
 ('file={disk},if=scsi,format=raw,readonly=on','file={disk},if=scsi,format=raw')]:
    if text.count(old)!=1: raise RuntimeError(old)
    text=text.replace(old,new)
exec(compile(text,str(src),'exec'),env)
os.umask(0o077)
lab,extra,dest=map(lambda s:Path(s).resolve(),sys.argv[1:])
env['boot'](lab,lab/'worktrees/raid1-opt-02',lab/'lab-results/raid1-bbl-02/a/v2/candidate.ext4',
            dest,here/'guest.sh',extra=extra,partitioned=True)
