"""Reapply the two RX1 fault injectors only to private disposable RX2 guests."""
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
guest = here.parent/'guest'
scratch = Path(os.environ['N']).resolve()
out = Path(sys.argv[1]).resolve()
if scratch.parent != Path('/dev/shm') or scratch.stat().st_mode & 0o077:
    raise ValueError('private scratch')
if sys.argv[2:] == ['build']:
    for name in ('refill','retry'):
        if shutil.disk_usage(scratch).free < 3*2**30:
            raise ValueError('scratch margin')
        with tempfile.TemporaryDirectory(dir=scratch) as root:
            work = Path(root)/'build'
            sp.run(['bash',guest/(name+'.sh'),work],check=True,
                   env=dict(os.environ,J=str(scratch)))
            dest = out/(name+'-guest')
            dest.mkdir()
            for f in [work/'native',*work.glob('*.ko')]:
                shutil.copyfile(f,dest/f.name)
elif sys.argv[2:] == ['check']:
    text = (guest/'faults.py').read_text()
    old = 'e0a0e42e2e44d27d8d14530817686336abfbddd0c5a69136419919a78c54a604'
    if text.count(old)!=1:
        raise ValueError('unexpected RX1 pin')
    from pressure import KERNEL
    sp.run([sys.executable,'-B','-c',text.replace(old,KERNEL),out],cwd=guest,check=True)
else:
    raise ValueError('build or check')
