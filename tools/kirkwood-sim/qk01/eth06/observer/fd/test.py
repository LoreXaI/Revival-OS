"""One host compiler, generated fixture only. No service, procfs or network."""
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

# isolate.py listener() loop with a counter in the parent and synthetic input.
SHELL = r'''
set -eu
lp=42
inode=90
n=0
found=0
for fd in fixture/$lp/fd/*; do
    n=$((n+1))
    if test "$(readlink "$fd" 2>/dev/null || :)" = "socket:[$inode]"; then found=1; break; fi
done
printf '%s %s\n' "$found" "$n"
'''
HERE=Path(__file__).resolve().parent

def stat(ticks=789, name="service"):
    return ('42 ('+name+') S '+'0 '*18+str(ticks)+' '+'0 '*29+'0\n').encode()

def case(label, accepted, links=('socket:[90]',), *, fault='none', limit=64,
         raw=None, shell=1, mode=None, expect=None):
    global total
    with TemporaryDirectory(dir=tmp) as path:
        root=Path(path)/'fixture'
        pid=root/'42'
        fd=pid/'fd'
        fd.mkdir(parents=True)
        for i,link in enumerate(links):
            p=fd/str(i)
            if link is None:
                p.touch()
            else:
                p.symlink_to(link)
        if mode=='badname': (fd/'0').rename(fd/'000')
        if mode=='missing': fd.rename(pid/'away')
        if mode=='symlink':
            fd.rename(pid/'away')
            fd.symlink_to('away')
        if mode!='nostat': (pid/'stat').write_bytes(raw if raw is not None else stat())
        if fault=='start': (pid/'newstat').write_bytes(stat(790))
        if fault=='pid':
            (root/'newpid').mkdir()
            (root/'newpid/stat').write_bytes(stat())
        s=list(map(int,sp.check_output(['sh','-c',SHELL],cwd=path).split()))
        c=list(map(int,sp.check_output([exe,fault,str(limit)],cwd=path).split()))
        assert s[0]==shell and c[0]==accepted,(label,s,c)
        if expect is not None: assert c[1:]==expect,(label,c)
        if accepted: assert c[1]==2 and c[4]==1 and c[3]==c[2]+1
        total+=1
        if label == 'mixed':
            # readdir and shell glob may legitimately differ in order.
            assert s[1] == 4 and 1 <= c[2] <= 4
            print(label,*s,c[0],c[1],'1..4','2..5',c[4])
        else:
            print(label,*s,*c)

with TemporaryDirectory(dir=HERE) as tmp:
    exe=Path(tmp)/'fixture-test'
    sp.run(['cc','-std=c11','-O1','-Wall','-Wextra','-Werror','-pedantic',
            'listener_fd.c','fixture.c','-Wl,--wrap=readlinkat','-o',exe],
           cwd=HERE,env={**os.environ,'TMPDIR':tmp},check=True)
    total=0
    print('case shell shell_calls C stat_reads examined link_reads confirmed')
    case('match',1,expect=[2,1,2,1])
    case('long-comm',1,raw=stat(name='a ) b ( c'))
    case('mixed',1,['pipe:[2]','socket:[9]','socket:[90]junk','socket:[90]'])
    case('empty',0,(),shell=0,expect=[1,0,0,0])
    case('other-inode',0,['socket:[91]'],shell=0)
    case('garbage-tail',0,['socket:[90]'+'x'*500],shell=0)
    case('nonlink',0,[None],shell=0)
    case('wrong-prefix',0,['socketX:[90]'],shell=0)
    case('missing-fds',0,mode='missing',shell=0)
    case('symlink-fds',0,mode='symlink')
    case('noncanonical-fd',0,mode='badname')
    case('no-stat',0,mode='nostat')
    case('wrong-pid',0,raw=stat().replace(b'42 ',b'43 ',1))
    for ticks in [0,'', '0789', 791, '789X',2**64+789]:
        case('invalid-start-'+str(ticks),0,raw=stat(ticks))
    case('truncated',0,raw=stat()[:-1])
    case('two-records',0,raw=stat()+stat())
    case('huge-stat',0,raw=b'a'*4096)
    for fault in ('denied','lost','changed','pid','start'):
        case(fault,0,fault=fault)
    case('blocked-then-present',0,['socket:[90]']*2,fault='first',expect=[1,1,1,0])
    case('budget-zero',0,limit=0,expect=[0,0,0,0])
    case('budget-oversize',0,limit=1025,expect=[0,0,0,0])
    case('budget-hit',0,['pipe:[45]']*12,limit=5,shell=0,expect=[1,5,5,0])
    case('full-scan',0,['pipe:[45]']*32,shell=0,expect=[1,32,32,0])
    case('early-stop',1,['socket:[90]']*12,limit=1,expect=[2,1,2,1])
    print('passed',total)
