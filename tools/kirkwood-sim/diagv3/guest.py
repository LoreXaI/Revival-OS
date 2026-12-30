"""Extend the pinned kit2 functional fixture, loopback in an isolated guest."""
from pathlib import Path
from hashlib import sha256
import argparse
import os
import shutil
import subprocess as sp
import sys
from generate import change

HERE=Path(__file__).resolve().parent


def run(hr,work,kernel,images,qemu,cc):
    src=(hr/'guest.py').read_bytes()
    shell=(hr/'guest.sh').read_bytes()
    if sha256(src).hexdigest()!='c839f6f906a4e3f338f12376a06f96f08de34578df9ca02f828034e772ddb5b3':
        raise ValueError('guest')
    if sha256(shell).hexdigest()!='67af91b4cdb7ddcadc4b2e22aae82950bcb2baf2178d7a1c0e1380e0f88eb0dd':
        raise ValueError('guest.sh')
    work.mkdir(mode=0o700)
    for n in ('collect.c','fixture.c'):
        shutil.copyfile(hr/n,work/n)
    py=change(src.decode(),"here.parents[1]",repr_root(hr))
    py=change(py,"'hrlog','hr','ref2'","'hrlog','hr','ref2','ref3','guard','guardlog','ref3b'")
    script=change(shell.decode(),'capture ref2 192 0 65535',
                  (HERE/'guest.inc').read_text()+'\ncapture ref2 192 0 65535')
    script=change(script,'ref2.bin /run/save/','ref2.bin ref3.bin guard.bin guardlog.bin ref3b.bin /run/save/')
    (work/'guest.sh').write_text(script)
    (work/'guest.py').write_text(py)
    sp.run([sys.executable,'-B',work/'guest.py',images,qemu,kernel,cc,work/'run'],check=True)
    data=(work/'run/console').read_text(errors='replace')
    if 'PASS-HR' not in data or any(w in data for w in ('BUG:', 'WARNING: CPU:', 'Kernel panic')):
        raise ValueError('console')


def repr_root(hr):
    return 'Path('+repr(str(hr.parents[1]))+')'


if __name__=='__main__':
    os.umask(0o077)
    run(*[Path(k).absolute() for k in sys.argv[1:]])
