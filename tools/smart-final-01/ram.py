"""Generate a root-specific RAM kit. Does not install or activate it."""
import os, hashlib, subprocess as sp, sys, json, stat, tempfile
from pathlib import Path
from layer import BASE, sha, require, attributes, debug

here=Path(__file__).resolve().parent
os.umask(0o077)
base, stage, out = [Path(p).resolve() for p in sys.argv[1:]]
require(sha(base)==BASE and stage.name in ('core','builtin','opt','pause'),'profile')
out.mkdir(mode=0o700)
paths=['/usr/sbin/smartctl']
if stage.name=='pause':
    paths=['/usr/sbin/revival-storage-maintenance']
if stage.name=='core':
    paths+=[
        '/usr/libexec/revival/health-compat.sh',
        '/usr/sbin/revival-storage-health',
        '/usr/sbin/revival-storage-maintenance',
        '/usr/libexec/revival-telemetry',
        '/usr/share/revival-observer/public/storage.css',
        '/usr/share/revival-observer/public/view-storage-recovery.js',
        '/usr/share/revival-observer/public/view-storage-maintenance.js',
        '/usr/share/revival-observer/public/index.html']
if stage.name=='opt':
    paths=['/usr/sbin/revival-storage-health-c','/usr/lib/revival/storage-smart.sh',
           '/usr/libexec/revival/thermal/fan-sensors.sh','/usr/libexec/revival/thermal/thermal-checkpoint.sh']
pins={}
with tempfile.TemporaryDirectory() as work:
    rows=[]
    with open(Path(work)/'pins.h','w') as f:
        for i,k in enumerate(paths):
            old=debug(base,'cat '+k)
            new=(stage/k[1:]).read_bytes()
            mode=attributes(base,k)
            require(old!=new and int(mode,8)==stat.S_IMODE((stage/k[1:]).stat().st_mode),k)
            name='item%d'%i
            (out/name).write_bytes(new)
            (out/name).chmod(int(mode,8))
            for field,b in [('r',old),('t',new)]:
                f.write('static const unsigned char %s%d[]={\n'%(field,i))
                for j in range(0,len(b),64):
                    f.write(','.join(map(str,b[j:j+64]))+',\n')
                f.write('};\n')
            rows.append('{"%s","%s",%s,r%d,t%d,sizeof(r%d),sizeof(t%d)},'%(k,name,mode,i,i,i,i))
            pins[name]=[k,mode,hashlib.sha256(old).hexdigest(),sha(out/name)]
        f.write('static const struct item {const char *path,*name; mode_t mode; const unsigned char *ref,*trial; size_t a,b;} items[]={\n')
        f.write('\n'.join(rows)+'\n};\n')
    sp.run([os.environ['CC'],'-static','-std=c11','-O2','-Wall','-Wextra','-Werror','-s',
            '-fstack-protector-strong',*(['-DCERTIFY_ONLY'] if stage.name=='pause' else []),'-I',work,here/'keeper.c','-o',out/'keeper'],check=True)
(out/'keeper').chmod(0o700)
obj=dict(p1=BASE,profile=stage.name,items=pins,keeper=sha(out/'keeper'),source=sha(here/'keeper.c'))
(out/'pins.json').write_text(json.dumps(obj,sort_keys=True,indent=2)+'\n')
print(sha(out/'pins.json'))
