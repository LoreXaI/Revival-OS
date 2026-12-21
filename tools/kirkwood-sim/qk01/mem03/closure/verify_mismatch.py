#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay 0011 offline and test the MD consumer with known parity errors."""
import hashlib, json, os, runpy, subprocess, sys, tempfile
from pathlib import Path
if sys.flags.optimize: raise RuntimeError("Run without -O")
base=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parent
sim=Path(sys.argv[2]).resolve()
linux=Path(sys.argv[3]).resolve()
scratch=Path(sys.argv[4]).resolve()
tools=sim/'tools/kirkwood-sim/qk01/mem03'
selector=tools/'check-cpu'
v=runpy.run_path(str(selector/'verify.py'))
def emit(*args):
    print(*args,flush=True)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def single(src,k,value):
    assert src.count(k)==1,k
    return src.replace(k,value)
def section(src,a,b):
    off=src.index(a)
    return src[off:src.index(b,off)]
def once(src,key):
    line,=[x for x in src.splitlines() if x.strip().startswith(key)]
    return line
hdr=linux/'drivers/md/raid5.h'
dma=linux/'include/linux/dmaengine.h'
for p in (selector/'verify.py',selector/'selector.c.in',v['OUTER'],hdr,dma):
    emit(p.name,digest(p))
with tempfile.TemporaryDirectory(dir=scratch) as folder:
    tmp=Path(folder)
    os.environ['TMPDIR']=folder
    tree=tmp/'linux'
    for k,h in v['INPUTS'].items():
        assert digest(linux/k)==h,k
        (tree/k).parent.mkdir(exist_ok=True,parents=True)
        (tree/k).write_bytes((linux/k).read_bytes())
    # Just as in the original verify.py, apply/revert both layers in scratch.
    target=tmp/'root'
    (target/v['PATCHES']).mkdir(parents=True)
    names=subprocess.check_output(['git','ls-tree','-r','--name-only',v['REV'],'--',v['PATCHES']],cwd=base,text=True).splitlines()
    assert len(names)==9 and str(v['INNER']) not in names
    for name in names:
        (target/name).write_bytes(subprocess.check_output(['git','show',v['REV']+':'+name],cwd=base))
    def hashes():
        return v['tree_hashes'](target),v['tree_hashes'](tree)
    old=hashes()
    v['apply'](target,v['OUTER'])
    v['apply'](tree,target/v['INNER'])
    emit('Selector tests')
    v['exercise'](tmp,tree)
    emit('MD check result tests')
    # Reuse actual generated validate() and 0011 selector, only replace main().
    src=(tmp/'selector.c').read_text().split('int main(void)')[0]
    src=single(src,'unsigned long long reshape_position;', 'unsigned long long reshape_position, resync_mismatches;')
    src=single(src,'int disks;', 'int disks; unsigned long long sector; struct {unsigned int zero_sum_result;} ops;')
    ds=dma.read_text()
    src=single(src,'#define SUM_CHECK_P 0',section(ds,'enum sum_check_bits {','/**')+section(ds,'enum sum_check_flags {','};')+'};')
    hdr=hdr.read_text()
    defs='\n'.join(once(hdr,k) for k in ('#define STRIPE_SIZE\t','#define STRIPE_SECTORS\t','#define RAID5_STRIPE_SECTORS(conf)\tSTRIPE_SECTORS'))
    raw=(linux/'drivers/md/raid5.c').read_text()
    def extract(s):
        return section(s,'if ((sh->ops.zero_sum_result & SUM_CHECK_P_RESULT) == 0)','\n\t\t\t} else {')
    md=extract(raw)
    assert md==extract((tree/'drivers/md/raid5.c').read_text())
    src+=single(single((here/'mismatch.c.in').read_text(),'/* DEFS */',defs),'/* MD */',md)
    (tmp/'md.c').write_text(src+'\n#endif\n')
    emit('C harness',digest(tmp/'md.c'))
    subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-O2','-DPAGE_SIZE=4096',
        '-DCONFIG_ARM','-DCONFIG_MV_XOR','-DCONFIG_ASYNC_TX_DMA','md.c','-o','md'],cwd=tmp,check=True)
    subprocess.run(['./md'],cwd=tmp,check=True)
    v['apply'](tree,target/v['INNER'],True)
    v['apply'](target,v['OUTER'],True)
    assert old==hashes()
emit('r5 and Linux 6.12.119 apply/revert PASS')
