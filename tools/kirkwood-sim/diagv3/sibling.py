#!/usr/bin/env python3
"""Relocate frozen kit2 build products, never link mutable files to their originals."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess as sp


HERE = Path(__file__).resolve().parent
MD = 'MD_RAID0 MD_RAID10 MD_RAID456 XOR_BLOCKS ASYNC_CORE ASYNC_MEMCPY ASYNC_XOR ASYNC_PQ ASYNC_RAID6_RECOV RAID6_PQ LIBCRC32C'


def check(ok,what):
    if not ok:
        raise ValueError(what)


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def stage(a,base,root):
    orig=base/a.kind
    root.mkdir(mode=0o700)
    check((orig/'recipe').read_text()=='tx\n','tx only')
    def overlay(rel):
        (root/rel).mkdir()
        for f in (orig/rel).iterdir():
            if f.relative_to(orig).as_posix() in ('src/mm','src/drivers','src/drivers/md'):
                overlay(f.relative_to(orig))
            else:
                (root/rel/f.name).symlink_to(f)
    overlay(Path('src'))
    for name in ('mm/readahead.c','drivers/md/raid1.c'):
        p=root/'src'/name
        check(p.is_symlink(),'private copy')
        p.unlink()
        sp.run(['cp','-p',orig/'src'/name,p],check=True)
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
    for p in [a.patch.resolve()]+([HERE.parent/"raid1read/md/RR-LBA.patch"] if a.rr else []):
        check(digest(p) in ('2f9c1b1e6fcd4bab784ecd361b8b0319eb4e3be4cea43f23a80d89f11e1cb8ac','a739f33542e5c62194d48df776120ed30c1e446a128287f685a10e468bb01d1b'),'delta')
        sp.run(['patch','-s','--batch','--fuzz=0','--forward','-p1','-i',p],
               cwd=root/'src',check=True)
    (root/'recipe').write_text(digest(a.patch)+(' + RR' if a.rr else '')+'\n')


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
    parser.add_argument('patch',type=Path)
    parser.add_argument('--rr',action='store_true')
    parser.add_argument('--jobs',type=int,default=3)
    args=parser.parse_args()
    base=args.base.resolve()
    root=args.work.resolve()
    check(not root.exists(),'isolated output')
    stage(args,base,root)
    build(args,base,root)
