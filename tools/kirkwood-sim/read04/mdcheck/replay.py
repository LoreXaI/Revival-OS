# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the 6.12.119 balance path in memory. No block devices or module loads."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
from itertools import product

from diagv3.hdd.layouts.replay import NEXT, PINS, compile_host, part, pinned
from ..first import require

HERE = Path(__file__).parent
CASES = ('ordinary retry blocked0 blocked1 fast0 fast1 bothfast degraded recovery resync '
         'slow both_slow absent fault partial prefix both_bad mixed_bad part_sync '
         'replacement ssd outside').split()
PATCH = {
    'next': (NEXT/'hdd-next.patch', '0aa7e9178e0530a98bb4ca96c63d1d5399cdaaeb26083e6cb3c2792da0929764'),
    'rr': (HERE.parents[1]/'raid1read/md/RR-LBA.patch',
           'a739f33542e5c62194d48df776120ed30c1e446a128287f685a10e468bb01d1b'),
    'relative512': (HERE/'relative512.patch', 'd2e0071087f000d7c3586b403fc43fe8edf8046d72c9b79e805d56f4a04201d5'),
    'relative': (HERE/'relative.patch', 'd844527630a2f551e1563e251f9cc94d89d002c734ec3f625ade4c3a5b7816db'),
    'keep': (HERE/'keep.patch', '1761dd3b7b971cda280a467a66d7dceb42fd05fc47d4c3ce90ffb85a7d39f040'),
}
COMMON = '8dc5d835ab007bc2d36ca02206a3e371b4b8693af88ec2f5c39656591dfe7b0c'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def apply(md, tmp, kind):
    src = md/'raid1.c'
    require(digest(src)==PINS['native/raid1.c'] and digest(md/'raid1-10.c')==COMMON, 'source')
    chain = {'native': (), 'next': ('next',), 'keep': ('next','keep'),
             'relative512': ('next','keep','relative','relative512'),
             'relative': ('next','keep','relative'), 'rr': ('rr',)}
    for name in chain[kind]:
        patch, pin = PATCH[name]
        require(digest(patch)==pin, name)
        dest = tmp/(kind+'-'+name+'.c')
        subprocess.run(['patch','--batch','--quiet','--fuzz=0','-o',dest,src,patch], check=True)
        if name=='next':
            require(digest(dest)==PINS['next/raid1.c'], 'archived patch')
        src = dest
    return src


def compile_one(md, tmp, kind):
    s = apply(md, tmp, kind).read_text()
    h = pinned(md,'md.h')
    common = (md/'raid1-10.c').read_text()
    code = (HERE/'fixture.h').read_text()
    code += part(h,'static inline int rdev_has_badblock(', 'extern int rdev_set_badblocks')
    code += common[common.index('static inline int raid1_check_read_range('):]
    code += part(s,'static void update_read_sectors(', 'static void wake_up_barrier(')
    case = (HERE/'check.inc').read_text()
    case = case.replace('/* ERROR */',part(s,'if (uptodate) {\n\t\tset_bit(R1BIO_Uptodate, &r1_bio->state);\n\t} else if (test_bit(FailFast',
                                        '\n\tif (uptodate) {\n\t\traid_end_bio_io'))
    case = case.replace('/* SUBMIT */',part(s,'if (test_bit(FailFast, &mirror->rdev->flags) &&','read_bio->bi_private = r1_bio;'))
    if kind!='native':
        case = case.replace('/* CONFIG */',('read_region_kb' if kind=='rr' else 'hdd_next_kib')+'=limit;')
    if kind in ('keep','relative','relative512','rr'):
        require('err_path || r1bio_existed' in s, 'caller')
        case = case.replace('/* RETRY */',', kind==RETRY')
    return compile_host(tmp, kind, code+case)


def probe(lib, case, seq, busy, req, limit, spread=2048, length=256):
    v = lib.probe(CASES.index(case), seq, busy, req, limit, spread, length)
    return [(v&7)-1, v>>6, v>>3&1, v>>4&1, v>>5&1]


def edge_check(lib,wide_only):
    # All lengths and credit in KiB. C takes sector offsets and lengths.
    checked = 0
    switches = 0
    for limit,size,disk,busy in product((512,1024,2048,4096),(128,512),range(2),range(4)):
        for distance in range(64,limit*3+128,64):
            v = probe(lib,'ordinary',1<<disk,busy,0,limit,2*distance,2*size)
            # Independent construction via explicit group boundaries.
            crossing = any(distance-size < b <= distance for b in range(limit,distance+1,limit))
            switch = crossing and busy==(1<<disk) and (size==512 or not wide_only)
            require(v[0]==(disk^int(switch)) and v[2]==disk, (limit,size,disk,busy,distance,v))
            switches += switch
            checked += 1
    return dict(checked=checked, switches=switches)


def run(md):
    with tempfile.TemporaryDirectory() as tmp:
        libs = {k:compile_one(md,Path(tmp),k) for k in ('native',*PATCH)}
        result = {}
        for case in CASES:
            diffs = {k:[0]*5 for k in PATCH}
            for seq,busy,req,length in product(range(4),range(4),range(4),(256,1024)):
                args = case,seq,busy,req
                ref = probe(libs['native'],*args,128,length=length)
                for k in PATCH:
                    lib = libs[k]
                    require(probe(lib,*args,0,length=length)==ref,'disabled')
                    v = probe(lib,*args,128,length=length)
                    for i,(a,b) in enumerate(zip(ref,v)):
                        diffs[k][i] += a!=b
                    if k in ('keep','relative','relative512'):
                        require(v[1:]==ref[1:] and (v==ref or case=='ordinary'), args)
            result[case] = diffs
        examples = {}
        for case,seq,busy,req in [('ordinary',1,0,0),('ordinary',1,1,0),('ordinary',1,3,0),
                                  ('fast0',1,3,1),('retry',1,1,0),('prefix',1,1,0),
                                  ('both_bad',1,1,0),('partial',1,1,0)]:
            key = f'{case}-{seq}-{busy}-{req}'
            examples[key] = {k:probe(lib,case,seq,busy,req,128) for k,lib in libs.items()}
        ex = examples['fast0-1-3-1']
        require(ex['native']==[0,256,0,0,0] and ex['next']==[0,256,1,1,1], 'speculative failure')
        require(examples['prefix-1-1-0']['keep'][:2]==[1,64] and
                examples['both_bad-1-1-0']['keep'][0]==-1, 'BBL')
        return dict(boundary={k:edge_check(libs[k],k=='relative512') for k in ('relative','relative512')},
                    columns=['disk','length_sectors','r1bio_fast','md_fast','retry_on_error'],
                    examples=examples, differences_by_field_vs_native=result, cases_per_policy=len(CASES)*128,
                    pins={'raid1.c':PINS['native/raid1.c'],'md.h':PINS['md.h'],'raid1-10.c':COMMON,
                          **{k:v for k,(_,v) in PATCH.items()}}, scope='host single decisions, synthetic flags')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('md',type=Path)
    print(json.dumps(run(p.parse_args().md.resolve()),sort_keys=True,indent=2))
