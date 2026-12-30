"""Verify the frozen v2 and v3 kit link, compare objdump and ARM926 traces."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess as sp
import os
import importlib.util
import sys
import re
from receipt import check, reduce
from generate import DRIVER, generate


def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(a):
    t=a.work/'target'
    v2=a.base/'target'
    kit=a.work/'kit'
    d=json.loads((kit/'diag.json').read_text())
    old=json.loads((a.base/'kit2/diag.json').read_text())
    check(pin(a.base/'kit2/diag.json')=='358a069022cf33e40d695fef2eb0f2c09943e35892cd23bc3d47f8a85aa1c650','v2')
    for key in ('baseline','config','cpio','dtb','module_notes','modules_digest',
                'p1','p1_details','return_notes','return_p1','return_prefix','rollback',
                'rootfs','symvers','compared_modules'):
        check(d[key]==old[key],key)
    for f,h in d['artifacts'].items():
        check(pin(t/f)==pin(a.work/'replica'/f)==h,f)
    out={k:d[k] for k in ('artifacts','dtb','module_notes','modules_digest','p1','rootfs',
                            'config','symvers','compared_modules','image_B','resident_B',
                            'prefix_free_B','before_rootfs_free_B','forward','rollback',
                            'uImage','return_notes','return_prefix','forward_prefix')}
    out['manifest_sha256']=pin(kit/'diag.json')
    out['profiles']={'closed':0,'off':8,'guard':4}
    out['installed_by_C']=False
    out['fit_allowed']=False
    out['kit2_notes']=old['artifacts']['notes']
    out['original_source']=pin(v2/'src'/DRIVER)
    out['trial_source']=pin(t/'src'/DRIVER)
    out['code']={}
    for name,p in [('v2',v2),('v3',t)]:
        obj=(p/'obj'/DRIVER).with_suffix('.o')
        def dump(tool,*args):
            return sp.check_output([os.environ['CROSS_COMPILE']+tool,*args,obj.name],
                                   cwd=obj.parent,text=True)
        fn=dump('objdump','-dr').split('<mv643xx_eth_collect_events>:\n')[1].split('\n\n')[0]
        lines=fn.splitlines()
        i,=[j for j,s in enumerate(lines) if 'ldr' in s and '#72]' in s]
        out['code'][name]=dict(driver=pin(obj),text_data_bss=list(map(int,dump('size').splitlines()[1].split()[:3])),
            command=[s.strip().expandtabs() for s in lines[i-9:i+5]])
    sys.path.insert(0,str(a.candidate/'tools/hr-softirq-01'))
    import events
    trace=importlib.util.spec_from_file_location('v2trace',a.candidate/'tools/hr-softirq-01/trace.py')
    v2trace=importlib.util.module_from_spec(trace)
    trace.loader.exec_module(v2trace)
    run=a.guest/'run'
    check('PASS-V3' in (run/'console').read_text(errors='replace'),'guest')
    out['guest']={'kernel':pin(a.work/'guest/obj/arch/arm/boot/zImage'),
                  'console':pin(run/'console'),'v2':{},'v3':{}}
    for k in ('ref','obs','hrlog','hr','ref2'):
        h,r=v2trace.unpack((run/(k+'.bin')).read_bytes())
        out['guest']['v2'][k]=dict(mode=h['mode'],events=len(r),sha256=pin(run/(k+'.bin')))
    for k,m,b in [('ref3',8,0),('guard',4,0),('guardlog',4,451),('ref3b',8,0)]:
        result=reduce((run/(k+'.bin')).read_bytes(),m,b,65535 if b else 1,5000,events.decode)
        check(result['margin_ns']>=100000000,'insufficient margin')
        out['guest']['v3'][k]=result
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('base','work','guest','candidate'):
        p.add_argument(name,type=Path)
    print(json.dumps(audit(p.parse_args()),indent=2,sort_keys=True))
