"""Rebuild just the H3 driver in a new directory. No loading, linking or MMIO."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
from generate import DRIVER, generate

HERE = Path(__file__).resolve().parent
OBJECT = '79f6b2c8f1a6ebfa4f5f5271e4883ca299e98e55cad23974e5f7a053e36fb292'
SERIES = ('ref','guard','joint','rx','guard+joint','guard+joint+rx')


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def run(obj, src, out):
    out.mkdir(mode=0o700)
    original = src/DRIVER
    generate(original,out/'diffs')
    for f in (out/'diffs').glob('*.patch'):
        require(f.read_bytes()==(HERE/'patches'/f.name).read_bytes(), f)
    rel=Path(DRIVER).with_suffix('.o')
    saved=obj/rel.parent/('.'+rel.name+'.cmd')
    require(digest(obj/rel)==OBJECT,'reference object')
    line=saved.read_text().splitlines()[0].split(' := ')[1]
    command=shlex.split(line.replace(str((obj/'source').resolve()),str(src)))
    command[1:1]=['-I./arch/arm/include','-I./include']
    require(command[-2:]==[str(rel),str(original)],'compiler arguments')
    cross=command[0].removesuffix('gcc')
    results=dict(command_sha256=digest(saved),compiler_sha256=digest(Path(command[0])),
                 config=digest(obj/'.config'),series={})
    for name in SERIES:
        root=out/name
        f=root/DRIVER
        f.parent.mkdir(parents=True)
        for folder in ('include','arch/arm/include'):
            shutil.copytree(obj/folder,root/folder)
        shutil.copyfile(original,f)
        patches=[] if name=='ref' else [out/'diffs'/(n+'.patch') for n in name.split('+')]
        def apply(patch,mode):
            subprocess.run(['patch','-s','--batch','--fuzz=0',mode,'-p1','-i',patch],cwd=root,check=True)
        for patch in patches:
            apply(patch,'--forward')
        subprocess.run(command[:-1]+[DRIVER],cwd=root,check=True)
        binary=root/rel
        def dump(tool,*args):
            return subprocess.check_output([cross+tool,*args,rel],cwd=root,text=True)
        listing=dump('objdump','-dr')
        (root/'code.txt').write_text(listing)
        sym={}
        for row in dump('nm','-S').splitlines():
            tok=row.split()
            if len(tok)==4 and tok[2] in 'tT' and any(t in tok[3] for t in
                    ('_kick','reclaim','_poll','collect_events','_irq','_xmit')):
                sym[tok[3]]=int(tok[1],16)
        info=dict(object=digest(binary),symbols_bytes=sym,source=digest(f),
                  listing=digest(root/'code.txt'),
                  text_data_bss=list(map(int,dump('size').splitlines()[1].split()[:3])))
        if not patches:
            require(info['object']==OBJECT,info)
        results['series'][name]=info
        shutil.copyfile(f,root/'input.c')
        for patch in reversed(patches):
            apply(patch,'-R')
        require(f.read_bytes()==original.read_bytes(),'reverse')
    (out/'arm.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    print({k:v['text_data_bss'] for k,v in results['series'].items()})


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ['obj','src','out']:
        parser.add_argument(arg,type=Path)
    opt=parser.parse_args()
    run(opt.obj.resolve(),opt.src.resolve(),opt.out.resolve())
