# SPDX-License-Identifier: GPL-3.0-or-later
"""One additional link using two replacement objects in the same disposable tree."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess as sp
import sys
import objects
from objects import DRIVER, TCP, sha, require

def digest(entries):
    return hashlib.sha256(json.dumps(entries,sort_keys=True).encode()).hexdigest()

def size(prefix,path):
    row = sp.check_output([prefix+'size',path],text=True).splitlines()[-1].split()
    return dict(zip(('text_B','data_B','bss_B'),map(int,row[:3])))

def stats(w,prefix,rel,info):
    obj=w/rel.with_suffix('.o')
    usage={}
    for line in obj.with_suffix('.su').read_text().splitlines():
        rec,nb,kind=line.split('\t')
        name=rec.rsplit(':',1)[-1]
        usage[name]=int(nb)
    info.update(size(prefix,obj))
    info.update(max_frame_B=max(usage.values()),frames_B={k:v for k,v in usage.items()
        if 'f25' in k or k.startswith(('t0_', '__tcp_retransmit_skb','mv643xx_eth_poll','mv643xx_eth_xmit'))})

def relink(w,env,prefix,build,tree,h3,earlier):
    members=sp.check_output([prefix+'ar','t','vmlinux.a'],cwd=w,text=True).splitlines()
    driver,tcp=[str(x.with_suffix('.o')) for x in (DRIVER,TCP)]
    require(len(members)==941 and members.count(driver)==members.count(tcp)==1,'members')
    inputs=members+['vmlinux.a','include/config/auto.conf','init/version-timestamp.o','.vmlinux.export.o',
                    'scripts/kallsyms','scripts/sorttable','arch/arm/kernel/vmlinux.lds']
    pins={f:sha(w/f) for f in set(inputs)-{driver}}
    prior=earlier['prior']
    require(digest(pins)==prior['common_inputs'],'unexpected common members')
    pins.pop(tcp)
    report=dict(unchanged_members=len(members)-2,common_inputs_sha256=digest(pins))
    stock=objects.stock(w,build,tree,w/'copy'/DRIVER)
    for rel in (DRIVER,TCP):
        stats(w,prefix,rel,stock[rel.name])
    report['control_objects']=stock
    variant=bool(os.environ.get('F25_DIR'))
    if variant:
        new={}
        for rel in (DRIVER,TCP):
            src=Path(os.environ['F25_DIR'])/('T0.c' if rel==DRIVER else 'tcp_output.c')
            pin=os.environ['F25_ETH_SHA' if rel==DRIVER else 'F25_TCP_SHA']
            require(not src.is_symlink() and sha(src)==pin,'variant source')
            info=objects.compile_one(w,build,tree,src,rel,True)
            require(info['source_sha256']==pin and info['object_sha256']!=stock[rel.name]['object_sha256'],'variant object')
            stats(w,prefix,rel,info)
            new[rel.name]=info
        report['observer_objects']=new
        for symbol in ('mv_f25_active','mv_f25_retransmit'):
            for obj in (tcp,driver):
                rows=[r for r in earlier['symbols'](w/obj) if r[7]==symbol]
                require(len(rows)==1 and rows[0][4]=='GLOBAL' and
                        (rows[0][6]=='UND')==(obj==tcp),'object binding '+symbol)
    saved=(build/'.vmlinux.cmd').read_text().splitlines()[0]
    script,ld,flags,vflags=shlex.split(saved.split(' := ')[1].split(';')[0])
    require(script==str(tree/'scripts/link-vmlinux.sh') and ld==prefix+'ld','linker')
    sp.run(['sh',script,ld,flags,vflags],cwd=w,env=env,check=True,stdout=sys.stderr)
    sp.run([prefix+'objcopy','--dump-section','.notes=notes','vmlinux','copy.elf'],cwd=w,check=True)
    info={key:sha(w/key) for key in ('vmlinux','System.map','notes')}
    info.update(file_B=(w/'vmlinux').stat().st_size,driver=sha(w/driver))
    info.update(size(prefix,w/'vmlinux'))
    hold=dict(common=prior['common'],F25=info)
    earlier['image'](w,'F25',env,prefix,build,tree,h3,hold)
    require(all(sha(w/f)==d for f,d in pins.items()),'invariant inputs')
    n,d=earlier['exports'](w/'vmlinux')
    require(n==6301 and d==earlier['result']['T0']['exports_sha256'],'export names')
    if not variant:
        require(info==prior['T0'],'identity control')
    for key in list(info):
        if key.startswith('projected_'):
            del info[key]
    report.update(exports=n,exports_sha256=d,enabled_in_build=variant,image=info,
                  delta_B={mode:{k:info[k]-prior[mode][k] for k in (
                        'text_B','data_B','bss_B','Image_B','zImage_B','resident_B')}
                    for mode in ('H3','T0')})
    return report
