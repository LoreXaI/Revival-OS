# SPDX-License-Identifier: GPL-3.0-or-later
"""H3 production objects only. Compare against both G512 and E256."""
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess as sp
import sys
from unittest.mock import patch

from . import boundaries, cost, native_cost
from .shorter import threshold
from .variants import early, phase, require

PRIMARY = (8, 16, 32, 64, 128)
BASE = Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence'
FILE = 'mm/readahead.c'


def delta(old, new):
    return ''.join(unified_diff(old.splitlines(True), new.splitlines(True), 'a/'+FILE, 'b/'+FILE))


def check_change(old, new, n):
    # Independent of the text substitution performed by shorter.threshold.
    actual = [(a,b) for a,b in zip(old.splitlines(True),new.splitlines(True),strict=True) if a != b]
    edits = [(128,n), (4096,n*32), (4096,n*32), (4128,n*32+32), (4128,n*32+32)]
    if n == 128:
        edits = []
    require(len(actual)==len(edits), 'extra edits')
    for (a,b),(x,y) in zip(actual,edits,strict=True):
        require(a.count(str(x))==1 and a.replace(str(x),str(y))==b, 'not a constant change')


def cycle(folder, before, diff, after):
    if not diff:
        require(before == after, 'empty patch')
        return
    src = folder/FILE
    src.parent.mkdir(parents=True)
    src.write_text(before)
    for flags,goal in [([],after), (['--reverse'],before)]:
        sp.run(['git','apply',*flags,'-'],input=diff,text=True,cwd=folder,check=True)
        require(src.read_text()==goal, 'round trip')


def guards(src, n):
    # Keep the original synthetic 4 KiB geometry. Only the credit in SETUP changes.
    harness = boundaries.MAIN.replace('EARLY?4128:4096',f'EARLY?{32*(n+1)}:4096')
    harness = harness.replace('j<128;', f'j<{n};')
    with patch.object(boundaries,'MAIN',harness):
        row = boundaries.audit(src,'E256')
    require(row['pressure']==36 and not row['pair_levels'], 'incomplete guards')
    return dict(pressure=row['pressure'], gate_denials=harness.count('DENY(')-1+2,
                before_first=n, first_tail=32, renewal_tail=64)


def compact_path(mode,event):
    # 3 words removed relative to M16. See THRESHOLD_ARM.md.
    name, enabled = cost.path(mode,event)
    return name, {pc - (12 if pc>=0x300 else 4 if pc>=0x288 else 0) for pc in enabled}


def normalized(asm, n):
    # All other instructions, operands, labels and relocations must match M1.
    raw = asm.read_text()
    for pc, value in [(0x14c,n*32-int(n==8)),(0x26c,n*32),(0x270,n*32+32),
                      (0x280,n*32+32),(0x2c8,n*32+32)]:
        op = 'moveq\tr3' if pc==0x270 else 'cmp\tr6'
        pattern = rf'^ *{pc:x}:\s+[0-9a-f]{{8}}\s+{op}, #{value}\s+@ 0x{value:x}$'
        raw, found = re.subn(pattern,f'credit {pc:x}',raw,flags=re.M)
        require(found==1, 'review A32 immediate')
    if n==8:
        # credit <= 255 and credit < 256 select exactly the same integers.
        for pc,op in [(0x150,'add'),(0x154,'str'),(0x158,'b')]:
            raw, found = re.subn(rf'(^ *{pc:x}:\s+)9([0-9a-f]{{7}}\s+{op})ls\b',
                                 r'\g<1>3\g<2>cc',raw,flags=re.M)
            require(found==1, 'review M1 condition')
    return raw


def path_cost(work, mode, n, baseline):
    obj = work/mode/'phase'
    asm = obj/'asm.txt'
    compact = n<128
    if compact:
        require(normalized(asm,n)==baseline, 'different code path')
    else:
        require(phase.digest(asm)==cost.PINS['E256'], 'E256')
    (work/mode/'E256').mkdir()
    (work/mode/'E256/readahead.txt').write_bytes(asm.read_bytes())
    path = compact_path if compact else native_cost.path
    with patch.object(native_cost,'path',path), patch.dict(native_cost.PINS,E256=phase.digest(asm)):
        events = native_cost.audit('E256',work/mode)['events']
    # 264 MiB within a larger cold file. First eligible marker p32.
    # Initial grant leaves 32 pages, next marker follows after another 64.
    renew = len(range(32+n*32+96,264*256,128))
    counts = dict(S0=1,A=1,C=n,first=1,renew=renew)
    total = {k:sum(events[ev][k]*count for ev,count in counts.items())
             for k in ('slots','predicate_true','conditional_B')}
    return dict(events=events, ordered_264_MiB=dict(counts=counts,**total))


def review(tree, work, extra=()):
    work.mkdir()
    original = (tree/'src'/FILE).read_text()
    e256 = early(original)
    old = json.loads((BASE/'grow-final-01/v1/arm.json').read_text())['E256']
    m1 = json.loads((BASE/'grow-final-02/v1/m1.json').read_text())
    rows = {}
    for n in dict.fromkeys((*PRIMARY,*extra)):
        new = threshold(e256,n)
        check_change(e256,new,n)
        mode = f'M{n/8:g}'
        here = work/mode
        with patch.multiple(phase,OLD=original,NEW=new):
            result = phase.build(tree,here)
        if n==8:
            require(result==m1,'M1 archival parity')
            baseline = normalized(here/'phase/asm.txt',n)
        if n==128:
            require(result['phase']==old['phase'] and result['patch']==old['patch'],'E256 parity')
        require(result['ref']==old['ref'] and result['config']==old['config'] and
                result['compiler']==old['compiler'] and result['cmd']==old['cmd'],'toolchain')
        diff = delta(e256,new)
        cycle(here/'G512',original,result['patch'],new)
        cycle(here/'M16',e256,diff,new)
        rows[mode] = dict(steps=n,credit=n*32,active=n*32+32,phase=result['phase'],
                          patch=result['patch'],vs_E256=diff,
                          patch_sha256=sha256(result['patch'].encode()).hexdigest(),
                          guards=guards(here/'phase'/FILE,n),
                          cost=path_cost(work,mode,n,baseline))
    return dict(modes=rows, **{k:old[k] for k in ('cmd','compiler','config','ref')})


if __name__=='__main__':
    b,d,*args = sys.argv[1:]
    print(json.dumps(review(Path(b).resolve(),Path(d).resolve(),map(int,args)),sort_keys=True,indent=2))
