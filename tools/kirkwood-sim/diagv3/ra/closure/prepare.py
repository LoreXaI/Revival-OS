"""Generate disposable ARM926 fixtures from the existing DIAG-v3 RA kit."""
from pathlib import Path
import os
import subprocess
import sys

here = Path(__file__).resolve().parent
ra = here.parent
kind = sys.argv[1]
out = Path(sys.argv[2]).resolve()
tmp = Path(os.environ['TMPDIR']).resolve()
if tmp.parent != Path('/dev/shm') or tmp.stat().st_mode & 0o077:
    raise ValueError('private TMPDIR in /dev/shm required')
if out.parent != tmp or out.exists() or kind not in ('nfs','reverse','ordinary','local','pressure','eio'):
    raise ValueError('new kit in TMPDIR required')
subprocess.run([sys.executable,'-B',ra/'nfs.py',ra.parents[1],out],check=True)
base = (ra/'fixture.c').read_text()
if kind=='eio':
    base=base.replace('#include <errno.h>', '#include <errno.h>\n#include <linux/fiemap.h>\n#include <linux/fs.h>\n#include <sys/ioctl.h>')
source = {'reverse':'nfs','ordinary':'nfs','pressure':'local'}.get(kind,kind)
body = (here/(source+'.inc')).read_text()
if kind=='reverse':
    body=body.replace('{0,128,256,2,0}','{0,256,128,2,0}')
if kind=='ordinary':
    body=body.replace('OK(!posix_fadvise(f,0,0,POSIX_FADV_RANDOM));','')
if kind in ('ordinary','reverse'):
    body=body.replace('scan(f,8*i*M,8*M);','scan(f,8*i*M,i==4?4*M:8*M);')
    body=body.replace('i==4?0:resident(fd,8*(i+1)*M)','resident(fd,i==4?36*M:8*(i+1)*M)')
    body=body.replace('i,mode,8*(i+1),ahead','i,mode,i==4?36:8*(i+1),ahead')
    body=body.replace('OK(!close(f));','scan(f,36*M,4*M); OK(!close(f));')
if kind=='pressure':
    body=body.replace('76*M','92*M').replace('anon_mib=76','anon_mib=92')
needle = 'if(!strcmp(argv[1],"guard")){'
if base.count(needle) != 1:
    raise ValueError('incompatible guest fixture')
(out/'fixture.c').write_text(base.replace(needle,body+' else '+needle))
if source=='nfs':
    shell=(out/'guest.sh').read_text().replace('echo 128 > "$ra"','echo 1024 > "$ra"')
    shell=shell.replace('/mnt/fixture nfs','/mnt/fixture capnfs')
else:
    shell=(ra/'guest.sh').read_text()
    modes='conflict advice concurrent pressure interrupt' if kind=='local' else kind
    shell=shell.replace('for mode in guard grow gap cap','for mode in '+modes)
    if kind=='pressure':
        snap='grep -E "^(pgscan_kswapd|pgscan_direct|pgsteal_kswapd|pgsteal_direct|oom_kill|workingset_refault_file) " /proc/vmstat'
        shell=shell.replace('/mnt/fixture "$mode"',snap+'\n/mnt/fixture "$mode"\n'+snap)
    if kind=='eio':
        shell=shell.replace('mkfs.ext4 -q /dev/md0','mkfs.ext4 -q -b 4096 /dev/md0')
        shell=shell.replace('/mnt/fixture seed', '/mnt/fixture seed\ngrep -qx 0 /sys/block/md0/md/dev-sdb3/offset\ngrep -qx 0 /sys/block/md0/md/dev-sdc3/offset')
s='echo "$old" > "$ra"'
shell=shell.replace(s,s+'\ntest "$(cat "$ra")" = "$old"')
(out/'guest.sh').write_text(shell)
