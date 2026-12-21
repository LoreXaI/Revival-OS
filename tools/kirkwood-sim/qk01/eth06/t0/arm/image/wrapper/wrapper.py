# SPDX-License-Identifier: GPL-3.0-or-later
"""Check ETH-T0 on the stock H3 layout. No output image or device operation."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

def need(ok, what):
    if not ok:
        raise ValueError(what)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def verified(p, expected):
    need(p.is_file(), p.name)
    b = p.read_bytes()
    need(sha(b) == expected, p.name)
    return b

fixture = Path(os.environ["FIXTURE"]).resolve()
repo = fixture.parents[4]
legacy = repo / 'recovery/nor-lab/simulate.py'
ram = repo / 'recovery/phase4/check_ram_map.py'
verified(legacy, '9355a8d1a683deda998bf8758d9eb43a80e946de0fa920b8a9fee8f6136b9b76')
verified(ram, '90dadd6f960235643e2c62e0ec68cfa63c4d7b236b35927a70c9b06c6e5b18f6')
nor = runpy.run_path(str(legacy))
layout = runpy.run_path(str(ram))
src = fixture / 'arm/image/image.py'
verified(src, '90889ff89f4775d32cf89c0875d1d85d2f0d45333bcff055adf19baa2de16aa0')
prior = json.loads(verified(src.with_name('result.json'),
     '6a318cfa14265388d185ee0776454e7c0229891c2f0a5d0d7e81512a27271702'))
mod = runpy.run_path(str(src))
image = mod['image']
result = dict(schema='eth06-t0-wrapper-v1',booted=False,physical=False,fit_allowed=False,
              live_reservations_checked=False,modules_loaded=False,images_saved=False)
h3 = Path(os.environ["H3DIR"])
receipt = json.loads(verified(h3/'receipt.json','d19096461b3e37d7509eaa037e416b0797cc1f1315d47efd10e2188d09a61acc'))
original = verified(h3/'pair/revival-direct.uImage',receipt['wrapper'])
root = verified(h3/'pair/RootFS1-stock.bin',receipt['rootfs1'])
need(len(root)==9<<20,'RootFS1 slot')
expanded = nor['inflate_gzip'](root)
need(expanded.startswith(b'070701') and len(expanded)==receipt['maintenance']['expanded_bytes'],'RootFS1')
dtb=original[-receipt['dtb_bytes']:]
need(sha(dtb)==receipt['dtb_sha256'],'DTB pin')
result.update(rootfs1_sha256=sha(root),expanded_B=len(expanded),dtb_sha256=sha(dtb),
              dtb_B=len(dtb),compared_prefix_B=1792*1024,slot_B=2<<20)
verified(h3/'Module.symvers',receipt['exports'])

def symbols(path):
    raw = subprocess.check_output(['readelf','-Ws',path],text=True)
    return [f for f in map(str.split,raw.splitlines()) if len(f)==8 and f[3]!='SECTION']

def export_names(rows):
    return {f[7].removeprefix('__ksymtab_') for f in rows
            if f[6]!='UND' and f[7].startswith('__ksymtab_')}

def module_names():
    inventory = verified(h3/'SHA256SUMS', '25c6c51f764bbdff462937d08a42f11d090138c166557117980a39ad8a4dc340')
    modules = {name:digest for digest,name in map(str.split,inventory.decode().splitlines()) if name.endswith('.ko')}
    need(len(modules)==49,'module count')
    imports,provided=set(),set()
    for name,pin in modules.items():
        path=h3/name
        data=verified(path,pin)
        need(b'vermagic='+receipt['release'].encode()+b' ' in data,'release')
        rows=symbols(path)
        imports.update(f[7] for f in rows if f[4]=='GLOBAL' and f[6]=='UND')
        provided.update(export_names(rows))
    return imports,provided

def exports(vmlinux):
    names=export_names(symbols(vmlinux))
    wanted={r[1] for r in map(str.split,(h3/'Module.symvers').read_text().splitlines()) if r[2]=='vmlinux'}
    need(len(names)==6301 and names==wanted,'kernel exports')
    need(not (imports - names - provided),'unresolved strong module imports')
    return len(names),sha('\n'.join(sorted(names)).encode())

imports,provided = module_names()
result.update(archive_modules=49,unique_strong_imports=len(imports),module_exports=len(provided),
              runtime_abi_qualified=False)

def checked(w,mode,env,prefix,build,tree,reference,out):
    image(w,mode,env,prefix,build,tree,reference,out)
    info=out[mode]
    need(info==prior[mode], 'prior '+mode)
    z=verified(w/'arch/arm/boot/zImage',info['zImage'])
    entry=layout['ZIMAGE_ENTRY']
    label=b'RC-INT-01 H3' if mode=='H3' else b'ETH-T0 v4 diagnostic'
    wrapper=nor['legacy'](z+dtb,2,0,entry,label)
    def validate(blob):
        payload,load,pc=nor['payload'](blob,2,0)
        need(load==entry==pc and len(blob)==64+len(payload),'address/size')
        need(layout['check_dtb'](payload,dtb)==len(z) and payload[:-len(dtb)]==z,'body')
    validate(wrapper)
    need(len(wrapper)==info['projected_wrapper_B'],'geometry')
    if mode=='H3':
        need(wrapper==original, 'reference image')
        need(sha(wrapper.ljust(1792*1024,b'\0'))==receipt['prefix_zero_sha256'],'reference prefix')
    log=io.StringIO()
    with contextlib.redirect_stdout(log):
        footprint=layout['check_decompression'](z+dtb,len(z),w/'vmlinux',w/'arch/arm/boot/compressed/vmlinux')
    need(footprint==info['resident_B'],'kernel footprint')
    dest=layout['KERNEL_DESTINATION']
    # Stock two-slot copy in RAM. The compressed RootFS1 is passed raw.
    spans=[(0,dest,'low memory'),(dest,dest+footprint,'kernel'),
           (0x800000,0xa00000,'kernel stage'),(0xa00000,0xa00000+len(root),'RootFS1'),
           (entry,entry+len(z)+len(dtb)+layout['ZIMAGE_WORKSPACE'],'execution')]
    layout['validate_intervals'](spans,False)
    damaged=bytearray(wrapper)
    damaged[64]^=1
    bad=(bytes(damaged),wrapper[:-1],wrapper+b'x',
         nor['legacy'](z+dtb,2,0,entry+4,label),nor['legacy'](z+dtb[:-1]+bytes([dtb[-1]^1]),2,0,entry,label))
    for blob in bad:
        try:
            validate(blob)
        except ValueError:
            continue
        raise ValueError('accepted wrong wrapper')
    n,d=exports(w/'vmlinux')
    if mode=='T0':
        need(d==result['H3']['exports_sha256'],'changed export names')
    result[mode]=dict(wrapper_sha256=sha(wrapper),wrapper_B=len(wrapper),notes_sha256=info['notes'],
                      prefix_free_B=1792*1024-len(wrapper),slot_free_B=(2<<20)-len(wrapper),
                      kernel_stage_gap_B=0x800000-dest-footprint,resident_B=footprint,
                      workspace=log.getvalue().strip(),exports=n,exports_sha256=d,bad_images_rejected=len(bad))

if __name__=='__main__':
    mod['main'].__globals__['image']=checked
    payload=io.StringIO()
    with contextlib.redirect_stdout(payload):
        mod['main']()
    need(json.loads(payload.getvalue())==prior,'original result drift')
    need(verified(h3/'pair/revival-direct.uImage',receipt['wrapper'])==original and
         verified(h3/'pair/RootFS1-stock.bin',receipt['rootfs1'])==root,'return pair')
    result['stock_pair_reverified']=True
    print(json.dumps(result,sort_keys=True,indent=2))
