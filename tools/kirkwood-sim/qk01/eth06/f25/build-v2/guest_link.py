# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the guest, then append the F25 observer to the guest link only."""
import gzip
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess as sp
import sys
import tempfile
from guest import probe
from objects import require, sha, TCP, DRIVER
from relink import digest


def relink(w):
    g=Path(os.environ['GUEST_BUILD'])
    tree=(g/'source').resolve()
    saved=(g/'.vmlinux.cmd').read_text().splitlines()[0]
    script,ld,flags,vflags=shlex.split(saved.split(' := ')[1].split(';')[0])
    require(script==str(tree/'scripts/link-vmlinux.sh') and ld.endswith('-ld'),'linker')
    require(sha(Path(script))=='9d853f5ef7ff0aa027457579a456b191036987e1b07482604f0181230d4ef22e','link script')
    prefix=ld[:-2]
    driver,tcp=[str(x.with_suffix('.o')) for x in (DRIVER,TCP)]
    members=sp.check_output([prefix+'ar','t','vmlinux.a'],cwd=g,text=True).splitlines()
    require(len(members)==1268 and members.count(tcp)==1 and driver not in members,'members')
    inputs=members+['vmlinux.a','include/config/auto.conf','init/version-timestamp.o','.vmlinux.export.o',
                    'scripts/kallsyms','scripts/sorttable','arch/arm/kernel/vmlinux.lds']
    require(all(not Path(s).is_absolute() and '..' not in Path(s).parts for s in inputs),'paths')
    require(sum((g/s).stat().st_size for s in inputs)<110*1024**2,'space')
    for s in set(inputs):
        (w/s).parent.mkdir(exist_ok=True,parents=True)
        shutil.copy(g/s,w/s)
    pins={f:sha(w/f) for f in set(inputs)-{tcp}}
    report=dict(schema='guest-f25-link-v1',common_inputs_sha256=digest(pins),physical=False,
                fit_allowed=False,booted=False,guest_driver_extra_object=True,members=len(members))
    include=[tree/'arch/arm/include',g/'arch/arm/include/generated',tree/'include',g/'include',
             tree/'arch/arm/include/uapi',g/'arch/arm/include/generated/uapi',tree/'include/uapi',g/'include/generated/uapi']
    env=dict(PATH=os.environ['PATH'],LC_ALL='C',TMPDIR=str(w),CONFIG_SHELL='/bin/sh',
        srctree=str(tree),objtree='.',SRCARCH='arm',KBUILD_LDS='arch/arm/kernel/vmlinux.lds',
        NM=prefix+'nm',CC=prefix+'gcc',MAKE='true',LINUXINCLUDE=' '.join('-I'+str(p) for p in include),
        KBUILD_CPPFLAGS='-D__KERNEL__ -D__ASSEMBLY__',KBUILD_AFLAGS='-march=armv5te -marm -msoft-float')
    boot=Path('arch/arm/boot')
    comp=boot/'compressed'
    dst=w/comp
    dst.mkdir(parents=True,exist_ok=True)
    objcopy=[prefix+'objcopy','-O','binary','-R','.comment','-S']
    def cmd(target, tool):
        src=g/comp/('.'+target+'.cmd')
        args=shlex.split(src.read_text().splitlines()[0].split(' := ',1)[1])
        require(args[0]==prefix+tool and args.count('-o')==1 and args[args.index('-o')+1]==str(comp/target),'argv')
        return args
    for mode in ('stock','F25'):
        if mode=='F25':
            report['objects']=probe(w,True)
            require(not report['objects']['missing'],'unresolved symbols')
            env.update(KBUILD_VMLINUX_LIBS=driver)
        sp.run(['sh',script,ld,flags,vflags],cwd=w,env=env,check=True,stdout=sys.stderr)
        require(all(sha(w/f)==d for f,d in pins.items()),'invariants')
        raw_path=w/boot/'Image'
        sp.run(objcopy+['vmlinux',raw_path],cwd=w,env=env,check=True)
        raw=raw_path.read_bytes()
        table={x[2]:int(x[0],16) for x in map(str.split,(w/'System.map').read_text().splitlines()) if len(x)==3}
        size=table['__bss_stop']-table['__bss_start']
        require(('mv_f25_active' in table)==(mode=='F25'),'F25 linkage')
        payload=sp.check_output(['gzip','-n','-f','-9'],input=raw,cwd=w,env=env)
        require(gzip.decompress(payload)==raw,'gzip')
        (dst/'piggy_data').write_bytes(payload)
        piggy=cmd('piggy.o','gcc')
        require(piggy[-1]==str(tree/comp/'piggy.S'),'source')
        piggy=['-I'+str(g/a[2:]) if a.startswith('-I./') else a for a in piggy]
        sp.run(piggy,cwd=w,env=env,check=True)
        link=cmd('vmlinux','ld')
        idx=link.index('--defsym')+1
        require(link[idx].startswith('_kernel_bss_size='),'ld bss')
        link[idx]='_kernel_bss_size='+str(size)
        fixed=[comp/'vmlinux.lds']+[Path(a) for a in link if a.endswith('.o') and a!=str(comp/'piggy.o')]
        require(len(fixed)==13 and all(f.parent==comp for f in fixed),'decompressor inputs')
        for f in fixed:
            shutil.copyfile(g/f,w/f)
        sp.run(link,cwd=w,env=env,check=True)
        sp.run(objcopy+[comp/'vmlinux',boot/'zImage'],cwd=w,env=env,check=True)
        z=w/boot/'zImage'
        require(z.read_bytes().count(payload)==1,'payload')
        info={s:sha(w/s) for s in ('vmlinux','System.map','arch/arm/boot/Image','arch/arm/boot/zImage')}
        print(mode,info,file=sys.stderr)
        if mode=='stock':
            require(all(sha(g/s)==v for s,v in info.items()),'stock guest drift')
            require(info['vmlinux']=='68ced50c95a184598bbe124e9ef0cdfcdda31dc7dae602b1876f62340a2eeabb'
                    and info['arch/arm/boot/zImage']=='77512f50d41f5c2ed13b36bc920b88236918ffd269014ce128de21e23c676b1f','guest reference')
        info.update(zImage_B=z.stat().st_size,bss_span_B=size)
        report[mode]=info
    with (Path(os.environ['F25_DIR'])/'guest.zImage').open('xb') as f:
        f.write(z.read_bytes())
    return report


if __name__=='__main__':
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        print(json.dumps(relink(Path(temp)),sort_keys=True,indent=2))
