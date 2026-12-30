"""Fork the instrumented guest. Only mm/readahead.c changes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def build(base,root,wide=False):
    os.umask(0o077)
    if root.exists() or not root.is_absolute() or not base.is_absolute():
        raise ValueError('fresh absolute output')
    pins=json.loads((base/'build.json').read_text())
    sp.run(['cp','-a',base,root],check=True)
    obj=root/'obj'
    for f in obj.rglob('*'):
        if f.is_symlink():
            name=os.readlink(f)
            if name.startswith(str(base)+'/'):
                f.unlink()
                f.symlink_to(name.replace(str(base),str(root)))
        elif f.name.endswith('.cmd') or f.name=='Makefile':
            raw=f.read_bytes()
            if str(base).encode() in raw:
                st=f.stat()
                f.write_bytes(raw.replace(str(base).encode(),str(root).encode()))
                os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    src=root/'src'
    ra=src/'mm/readahead.c'
    if (obj/'source').resolve()!=src or ra.is_symlink() or ra.stat().st_nlink!=1 or digest(ra)!=pins['ra']:
        raise ValueError('guest only')
    s=ra.read_text()
    anchor='static DEFINE_SPINLOCK(v3_lock);'
    call='do_page_cache_ra(ractl, 256, 32);'
    if s.count(anchor)!=1 or s.count(call)!=1:
        raise ValueError('delta')
    helper=(Path(__file__).parent/'order.inc').read_text()
    s=s.replace(anchor,helper+'\n'+anchor).replace(call,'v3_submit(ractl);')
    if wide:
        from wide import delta
        s=delta(s)
    ra.write_text(s)
    sp.run(['make','-s','-C',src,'O='+str(obj),'-j2','zImage'],check=True)
    for k,f in [('config',obj/'.config'),('raid1',src/'drivers/md/raid1.c'),
                ('scsi',src/'drivers/scsi/scsi_lib.c')]:
        if digest(f)!=pins[k]:
            raise ValueError(k)
    pins.update(ra=digest(ra),kernel=digest(obj/'arch/arm/boot/zImage'),vmlinux=digest(obj/'vmlinux'))
    (root/'build.json').write_text(json.dumps(pins,indent=2,sort_keys=True)+'\n')

if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:]==["wide"])
