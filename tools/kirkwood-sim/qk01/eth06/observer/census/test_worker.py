"""One private artificial directory per case. No access to live procfs."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess as sp
import sys
import tempfile

HERE=Path(__file__).resolve().parent
MIXED={'2':'pipe:[1]','0':'socket:[9]','10':'socket:[81]'}
MAX=2**64-1

# Normal-case differential oracle, the shape of the strict shell loop.
SHELL=r'''
set -efu
set +f
export LC_ALL=C
socks=
set -- tree/42/fd/*
for fd in "$@"; do
    link=$(readlink -n "$fd" && printf .) || exit 1
    case "$link" in
        socket:\[*\].)
            again=$(readlink -n "$fd" && printf .) || exit 1
            test "$link" = "$again" || exit 1
            number=$(printf '%s' "$link" | tr -cd '0-9')
            socks="$socks $number" ;;
    esac
done
printf '%s%s\n' "$#" "$socks"
'''
def check(ok,label):
    if not ok: raise ValueError(label)

def case(label, links=None, *, expected=None, fault='normal', stat=None,
         mode=None, compare=False):
    with tempfile.TemporaryDirectory(dir=tmp) as path:
        root=Path(path)
        pid=root/'tree/42'
        fds=pid/'fd'
        fds.mkdir(parents=True)
        image=root/'image'
        image.touch()
        (pid/'exe').symlink_to(image)
        line='42 (worker ) on task) S '+'0 '*18+'789 0 0\n'
        (pid/'stat').write_text(line if stat is None else stat)
        links=MIXED if links is None else links
        for k,v in links.items():
            f=fds/k
            if v is None:f.touch()
            else:f.symlink_to(v)
        if fault=='start':(root/'newstat').write_text(line.replace('789','790'))
        if fault=='pid':shutil.copytree(pid,root/'newpid',symlinks=True)
        if fault=='image':(root/'newimage').touch()
        if fault=='path':
            os.link(image,root/'alias')
            (root/'newlink').symlink_to(root/'alias')
        if mode=='badlink':
            (pid/'exe').unlink()
            (pid/'exe').symlink_to(str(image)+'\n')
        if mode=='fds':
            fds.rename(pid/'old')
            fds.symlink_to('old')
        if mode=='exe':image.unlink()
        r=sp.run([exe,fault,image],capture_output=True,cwd=root,timeout=5)
        check((r.returncode,r.stdout)==(int(expected is None),expected or b''),label)
        fields=r.stderr.decode().split()
        if expected is not None:
            check(int(fields[0])==2 and int(fields[1])==
                  len(links)+sum(v.startswith('socket:') for v in links.values()),(label,fields))
        if label=='lex':check(fields[2]=='0,0,10,10,2',label)
        if label=='deny-last':check(fields[1]=='5',label)
        if compare:
            check(sp.check_output(['sh','-c',SHELL],cwd=root)==expected,label)
        results.append(label)

with tempfile.TemporaryDirectory(dir=HERE) as tmp:
    exe=Path(tmp)/'test'
    sp.run([os.environ.get('CC','cc'),'-std=c11','-O1','-g','-Wall','-Wextra','-Werror',
            '-pedantic',*shlex.split(os.environ.get('CFLAGS','')),'-U_FORTIFY_SOURCE','-I',str(Path(sys.argv[1]).resolve()),
            'worker.c','worker_fixture.c','-Wl,--wrap=readlinkat','-o',exe],cwd=HERE,
           check=True,env={**os.environ,'TMPDIR':tmp})
    results=[]
    case('lex',expected=b'3 9 81\n',compare=True)
    case('no-sockets',{'0':'pipe:[99]','1':'anon_inode:[eventpoll]','2':'/x\n'},
         expected=b'3\n',compare=True)
    case('duplicate',{'9':'socket:[4]','8':'socket:[4]'},expected=b'2 4 4\n',compare=True)
    case('sparse',{'2147483647':'socket:[1]'},expected=b'1 1\n',compare=True)
    case('maximum',{str(i):f'socket:[{MAX}]' for i in range(1024)},
         expected=('1024'+f' {MAX}'*1024+'\n').encode())
    case('excess',{str(i):'pipe:[22]' for i in range(1025)})
    case('empty',{})
    case('nonlink',{'0':'socket:[9]','1':None})
    case('incomplete-stat',stat='42 (worker) S 0 0\n')
    for i,name in enumerate(('00','+1','-1','a','2147483648','.x','42949672960')):
        case('name-'+str(i),{name:'pipe:[3]'})
    for i,suffix in enumerate(('0','01','-1','+1','1x','',str(MAX+1),'1]junk[2')):
        case('inode-'+str(i),{'0':f'socket:[{suffix}]'})
    case('newline',{'0':'socket:[9]\n'})
    for fault in ('deny-last','lost-confirm','changed','truncated','add','remove','renumber',
                  'start','pid','image','path','stdout'):
        case(fault,fault=fault)
    for mode in ('badlink','fds','exe'):
        case(mode,mode=mode)
    print(json.dumps(dict(passed=len(results),tests=results),indent=2))
