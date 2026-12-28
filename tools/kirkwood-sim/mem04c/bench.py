# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone comparison. No scratch disk and no network in the guest."""
import os
import shutil
import subprocess as sp
import sys
from pathlib import Path
from statistics import median
from sim07.guest import arm926 as g
from . import HERE,check,sha,read


def switch_source():
    return sp.run(["patch","--silent","-o","-",HERE/"compare.c",HERE/"switch.patch"],
                  check=True,capture_output=True).stdout


def acquire(lab,work,switched=False):
    os.umask(0o077)
    work.mkdir(parents=True,mode=0o700)
    env=dict(os.environ,TMPDIR=str(work))
    p=g.inputs(lab)
    sys.path.insert(0,str(g.QK))
    from guest import seed_dtb
    p.update(source=HERE/'compare.c', forecast=HERE/('SWITCH.md' if switched else 'COMPARE.md'),
             user=lab/'legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-arm',
             hostcc=Path(shutil.which('gcc')))
    if switched:
        p["source"]=work/"switch.c"
        p["source"].write_bytes(switch_source())
    seed_dtb(p,work/'seeded.dtb')
    root=work/'fs'
    (root/'dev').mkdir(parents=True)
    def run(*cmd,stdout=None):
        sp.run(cmd,env=env,stdout=stdout,stderr=sp.STDOUT,check=True,timeout=240,
               stdin=sp.DEVNULL)
    flags=['-Os','-Wall','-Wextra','-Werror','-static','-fno-builtin-memcmp']
    run(p['cc'],*flags,'-march=armv5te','-mfloat-abi=soft','-DMC_INIT',p['source'],'-o',root/'init')
    run(p['hostcc'],*flags,p['source'],'-o',work/'native')
    image=work/'root.ext4'
    with image.open('xb') as f:
        f.truncate(8<<20)
    run('mkfs.ext4','-q','-F','-O','^has_journal','-d',root,image)
    run('e2fsck','-fn',image)
    p['native']=work/'native'
    opts=g.OPTIONS.copy()
    opts[opts.index('-m')+1]='144'
    pins=g.identity(p,work)
    g.write(work/'plan.json',dict(pins=pins,flags=flags,opts=opts))
    logs={}
    for name,cmd in {'host':[p['native']],'user':[p['user'],'-cpu','arm926',root/'init'],
            'system':[p['qemu'],*opts,'-kernel',p['kernel'],'-dtb',work/'seeded.dtb',
                '-drive',f'file={image},if=scsi,index=0,format=raw,snapshot=on',
                '-append',g.APPEND]}.items():
        log=work/(name+'.log')
        with log.open('xb') as f:
            run(*cmd,stdout=f)
        parse(log.read_text())
        logs[name]=sha(log)
        check(g.identity(p,work)==pins)
        print(name,'OK',flush=True)
    g.write(work/'end.json',dict(plan=sha(work/'plan.json'),logs=logs))


def parse(text):
    check(text.count('CMP DONE')==1 and 'COMPARE ERROR' not in text)
    rows=[]
    for line in text.splitlines():
        if line.startswith('CMP ') and line!='CMP DONE':
            row=list(map(int,line.split()[1:]))
            check(len(row)==20 and min(row[8:])>0)
            rows.append(row)
    n=len(rows)//2
    check(n in (52,75))
    for i,(a,b) in enumerate(zip(rows[:n],reversed(rows[n:]),strict=True)):
        check(a[:2]==[0,i] and b[:2]==[1,i] and a[2:8]==b[2:8])
    return rows


if __name__=='__main__':
    acquire(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),"--switch" in sys.argv)
