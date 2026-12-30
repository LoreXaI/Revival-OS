#!/usr/bin/env python3
"""Relocate frozen kit2 build products, never link mutable files to their originals."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess as sp
from generate import DRIVER, generate

HERE = Path(__file__).resolve().parent
BASE = '358a069022cf33e40d695fef2eb0f2c09943e35892cd23bc3d47f8a85aa1c650'
TARGET = '77418b0b9bb906767dde2c2ad07c23cb4483297d92efb7d070748aa2372154ca'
GUEST = '37ef6eaba2b85b254193226bcf4f3e7019adf089a8e25201fe55b08baa8f5d7a'
MD = 'MD_RAID0 MD_RAID10 MD_RAID456 XOR_BLOCKS ASYNC_CORE ASYNC_MEMCPY ASYNC_XOR ASYNC_PQ ASYNC_RAID6_RECOV RAID6_PQ LIBCRC32C'


def check(ok,what):
    if not ok:
        raise ValueError(what)


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def stage(a,base,root):
    orig=base/a.kind
    check(digest(base/'kit2/diag.json')==BASE,'kit2')
    check(digest(orig/'obj/vmlinux')==(GUEST if a.kind=='guest' else TARGET),'v2')
    delta=''.join(generate(base/'target/src'))
    check(delta==(HERE/'v3.patch').read_text(),'delta')
    root.mkdir(mode=0o700)
    # The guest used an older MAC source. Use target sources for all three.
    sp.run(['cp','-a',base/'target/src',root/'src'],check=True)
    sp.run(['cp','-a',orig/'obj',root/'obj'],check=True)
    old=str(orig).encode()
    for f in (root/'obj').rglob('*'):
        if f.is_symlink():
            name=os.readlink(f)
            if name.startswith('/'):
                check(name.startswith(str(orig)+'/'),name)
                f.unlink()
                f.symlink_to(name.replace(str(orig),str(root)))
        elif f.name.endswith('.cmd') or f.name=='Makefile':
            raw=f.read_bytes()
            if old in raw:
                st=f.stat()
                f.write_bytes(raw.replace(old,str(root).encode()))
                os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    check((root/'obj/source').resolve()==root/'src','relocation')
    for p in [HERE/'v3.patch']+([HERE/'ra/ra.patch'] if a.ra else []):
        sp.run(['patch','-s','--batch','--fuzz=0','--forward','-p1','-i',p],
               cwd=root/'src',check=True)
    (root/'recipe').write_text('ra\n' if a.ra else 'tx\n')


def build(a,base,root):
    opts=[] if a.kind=='guest' else ['CONFIG_'+k+'=m' for k in MD.split()]
    cmd=['make','-s','-C',root/'src','O='+str(root/'obj'),'-j'+str(a.jobs)]
    sp.run([*cmd,'zImage','modules',*opts],check=True)
    check(digest(base/a.kind/'obj/.config')==digest(root/'obj/.config'),'kconfig')
    sp.run([*cmd,'INSTALL_MOD_PATH='+str(root/'modules'),'INSTALL_MOD_STRIP=1',
            'modules_install'],check=True)
    sp.run([os.environ['CROSS_COMPILE']+'objcopy','--dump-section',
            '.notes='+str(root/'notes'),root/'obj/vmlinux',root/'copy.elf'],check=True)
    for f in ['notes','obj/vmlinux','obj/Module.symvers','obj/arch/arm/boot/zImage']:
        print(a.kind,f,digest(root/f))


if __name__=='__main__':
    os.umask(0o077)
    parser=argparse.ArgumentParser()
    parser.add_argument('base',type=Path)
    parser.add_argument('work',type=Path)
    parser.add_argument('kind',choices=['target','replica','guest'])
    parser.add_argument('--ra',action='store_true')
    parser.add_argument('--jobs',type=int,default=3)
    args=parser.parse_args()
    base=args.base.resolve()
    root=args.work.resolve()/args.kind
    check(not root.is_relative_to(base),'isolated output')
    stage(args,base,root)
    build(args,base,root)
