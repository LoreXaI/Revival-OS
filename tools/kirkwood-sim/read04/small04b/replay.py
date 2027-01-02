# SPDX-License-Identifier: GPL-3.0-or-later
"""READ-04B single-decision differential plus H3 static cost. Scratch outputs only."""
import argparse
import difflib
from itertools import product
import json
from pathlib import Path
import re
import subprocess
from unittest.mock import patch

from .. import arm_objects
from ..first import require
from ..mdcheck import replay as md

HERE = Path(__file__).resolve().parent
PIN = 'c7927f56679a810f56b85bf0f65977cf70be9d6294ae624584f72f3f47bab6dc'
EXTRA = {
    'new_unit': 'md.unit=1;',
    'recover_offset': 'clear_bit(In_sync,&r[1].flags); r[1].recovery_offset=request.sector+len_in;',
    'unmarked': 'c.mirrors[0].seq_start=c.mirrors[1].seq_start=MaxSector;',
    'blank1': 'c.mirrors[1].rdev=NULL;',
    'old_head': 'c.mirrors[0].head_position=request.sector; c.mirrors[0].next_seq_sect=0;',
    'other_head': 'c.mirrors[1].head_position=request.sector;',
    'second_spare': 'c.mirrors[3].rdev=r+3;',
    'outside1': 'r[1].badblocks.count=2; r[1].badblocks.len=len_in;',
    'nonrot1': 'c.nonrot_disks=1; set_bit(Nonrot,&r[1].flags); r[1].bdev=1;',
    'fault1': 'set_bit(Faulty,&r[1].flags);',
    'blocked_retry': 'request.bios[0]=IO_BLOCKED; kind=RETRY;',
    'known_error': 'set_bit(FailFast,&r[0].flags); request.bios[1]=IO_BLOCKED; kind=RETRY;',
}


def source(folder, tmp, kind):
    if kind != 'small':
        return md.apply(folder, tmp, kind)
    src = md.apply(folder, tmp, 'native')
    require(md.digest(HERE/'small.patch') == PIN, 'probe patch')
    dest = tmp/'small.c'
    subprocess.run(['patch', '--batch', '--quiet', '--fuzz=0', '-o', dest, src,
                    HERE/'small.patch'], check=True)
    return dest


def fixture(folder, tmp):
    tmp.mkdir()
    (tmp/'fixture.h').write_bytes((md.HERE/'fixture.h').read_bytes())
    case = (md.HERE/'check.inc').read_text()
    require(case.count('/* CONFIG */') == 1, 'fixture')
    lines = ''.join(f'if (kind=={i}) {{ {src} }}\n' for i, src in enumerate(EXTRA.values(),len(md.CASES)))
    (tmp/'check.inc').write_text(case.replace('/* CONFIG */',lines+'/* CONFIG */'))
    # Same caller signature as relative512. Keep the two shared libraries distinct.
    small = tmp/'small'
    small.mkdir()
    source(folder, small, 'small')
    with patch.object(md, 'HERE', tmp):
        libs = [md.compile_one(folder, tmp, k) for k in ('native','relative512')]
        with patch.object(md, 'apply', lambda *args: small/'small.c'):
            libs.append(md.compile_one(folder, small, 'relative512'))
    return libs


def differential(libs):
    checked = 0
    switches = {}
    for case, seq, busy, req, limit, length in product(
            md.CASES, range(4), range(4), range(4),
            (0, 64, 128, 384, 512, 1024, 4096, 8192, 16384),
            (8, 128, 256, 512, 1023, 1024, 1025, 2048)):
        args = case,seq,busy,req,limit,2048,length
        native, ref, small = [md.probe(lib,*args) for lib in libs]
        require(small == ref and small[1:] == native[1:], (args,native,ref,small))
        if small != native:
            require(length==1024 and limit in (128,512,1024) and
                    case in ('ordinary','other_head'), (args,small))
            switches[case] = switches.get(case,0)+1
        checked += 1
    edges = md.edge_check(libs[-1], True)
    examples = {}
    for case, seq, busy, distance, length in [
            ('ordinary',1,1,2048,1024), ('ordinary',3,3,2048,1024),
            ('other_head',1,3,2048,1024), ('ordinary',1,1,2048,256),
            ('ordinary',1,1,2304,1024), ('ordinary',1,1,3072,1024),
            ('old_head',0,1,2048,1024), ('known_error',1,1,2048,1024),
            ('prefix',1,1,2048,1024), ('retry',1,1,2048,1024)]:
        key = f'{case}-{seq}-{busy}-{distance}-{length}'
        examples[key] = [md.probe(lib,case,seq,busy,1,1024,distance,length) for lib in libs]
    return dict(checked=checked, different_disk_vs_native=switches, edges=edges,
                examples_native_relative512_small=examples)


def metrics(path, base):
    code = (path/'drivers/md/raid1.c').read_text()
    diff = list(difflib.unified_diff(base.splitlines(),code.splitlines(),n=0))[2:]
    counts = {}
    for mark, key in [('+','added'),('-','removed')]:
        lines = [l[1:].strip() for l in diff if l.startswith(mark)]
        counts[key] = sum(bool(l) and not l.startswith(('/*','*','//')) for l in lines)
        counts[key+'_decisions'] = len(re.findall(r'\bif\b|&&|\|\||\?', '\n'.join(lines)))
    asm = (path/'code.S').read_text()
    counts['arm_cond_branches'] = len(re.findall(
        r'^\s*[0-9a-f]+:\s+[0-9a-f]{8}\s+b(?:eq|ne|mi|pl|le|lt|gt|ge|cs|cc|hi|ls|vs|vc|lo|hs)\s', asm,re.M))
    counts['division_calls'] = len(re.findall(r'R_ARM_(?:CALL|JUMP24)\s+\S*div',asm))
    sizes = subprocess.check_output(['size','-A',path/'drivers/md/raid1.o'],text=True)
    counts['sections'] = {k:int(n) for k,n in re.findall(
        r'^(\.text|\.modinfo|__param)\s+(\d+)',sizes,re.M)}
    return counts


def run(tree,out):
    out.mkdir()
    arm = out/'arm'
    with patch.object(arm_objects,'apply',source), patch.dict(arm_objects.PATCH,small=None):
        data = arm_objects.run(tree, arm)
    base = (arm/'native/drivers/md/raid1.c').read_text()
    for k,row in data['results'].items():
        row.update(metrics(arm/k, base))
    libs = fixture(tree/'src/drivers/md',out/'host')
    with patch.object(md,'CASES',md.CASES+list(EXTRA)):
        result = differential(libs)
    return dict(arm=data,host=result,patch=PIN)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('tree',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    print(json.dumps(run(args.tree.resolve(),args.out.resolve()),indent=2,sort_keys=True))
