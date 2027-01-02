# SPDX-License-Identifier: GPL-3.0-or-later
"""ARM926 only. Adapt DIAG-V3/04B faults, then read while MD state changes."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
from diagv3.virtio.recipe import generate, sub
from diagv3.virtio.reduce import check_console, rule
from read04.mdcheck.replay import digest, require
from read04.virt04b.guest import P1

HERE = Path(__file__).parent
CFG = '40c6b42afb721b6415a9e351ccfe3e964e6c00c9941252000629cb3216f27a93'
MOD = '6ec4adcdeb62b21182223669dc932e86866b778ee35932636e97f1283a3676b6'
NOTE = 'e9907236f295206af9e4eac06341ab0a5e8df9b46bbe687d9f16125d51877953'
RAID1 = 'ecbacf2f132297f75130fde5dcd03d97db181f8ab1557c77afc153804efa3615'
FILES = ('mm/filemap.c', 'mm/readahead.c', 'fs/splice.c', 'fs/ext4/readpage.c')
CASES = ('G512','G512-R','E256','E256-R')


def build(root, arm, base, out):
    # PIPELINE builds have no Virtio. Reuse 04B's Virtio config in one
    # serial scratch build. Replace its experimental module and never load it.
    lab = root/'out/lab-results'
    old = lab/'raid1-read-04/guest-b/base'
    src = base/'source'
    obj = base/'kernel/obj'
    if not base.exists():
        base.mkdir()
        (base/'kernel').mkdir()
        for subdir in ('source','kernel/obj'):
            sp.run(['cp','-a',old/subdir,base/subdir],check=True)
        for f in obj.rglob('*'):
            if f.is_symlink() and os.path.isabs(os.readlink(f)):
                link=os.readlink(f)
                require(link.startswith(str(old)+'/'),'relocation')
                f.unlink()
                f.symlink_to(link.replace(str(old),str(base)))
            elif not f.is_symlink() and (f.name.endswith('.cmd') or f.name=='Makefile'):
                s=f.read_bytes()
                if os.fsencode(old) in s:
                    st=f.stat()
                    f.write_bytes(s.replace(os.fsencode(old),os.fsencode(base)))
                    os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    require((obj/'source').resolve()==src and digest(obj/'.config')==CFG, 'Virtio')
    ref=json.loads((arm/'build.json').read_text())
    for name in (*FILES,'drivers/md/raid1.c'):
        target=src/name
        require(target.parent.resolve()==target.parent,'scratch')
        other=arm/'base/source'/name
        require(digest(other)==(RAID1 if name.endswith('raid1.c') else ref[other.name]),name)
        if target.is_symlink() or digest(target)!=digest(other):
            target.unlink()
            shutil.copyfile(other,target)
    cross=(obj/'drivers/md/.raid1.o.cmd').read_text().split()[2].removesuffix('gcc')
    sp.run(['make','-s','-C',src,'O='+str(obj),'-j2','zImage'],check=True,
           env=dict(os.environ,ARCH='arm',CROSS_COMPILE=cross))
    require(digest(obj/'.config')==CFG,'config changed')
    shutil.copyfile(obj/'arch/arm/boot/zImage',out/'zImage')
    return dict(kernel=digest(out/'zImage'),config=CFG,md=RAID1,
                sources={name:digest(src/name) for name in FILES})


def prepare(dest, kernel):
    generate(dest,0,'rw',True)
    p=dest/'retry.py'
    s=sub(p.read_text(), 'p=b.inputs(lab,work)', f"""
k = here/'baseline/build/linux-6.12.119/arch/arm/boot'
k.mkdir(parents=True)
(k/'zImage').write_bytes((lab/'lab-results/raid1-opt-02/c/kit/native').read_bytes())
p=b.inputs(lab,here/'baseline')
p['root_md']=lab/'lab-results/smart-final-01/a/rc2/release/candidate.ext4'
b.check(sha(p['root_md'])=='{P1}', 'root')
""")
    # Keep launch.setup's native U module, SHA and ABI negative controls.
    s=s[:s.index('builtin=len(')]+f"b.check(sha(p['kernel'])=='{kernel}', 'guest')\n\n"+s[s.index('def install'):]
    s=s[:s.index('    if builtin:')]+s[s.index('    b.check(g.read_text().count("step=1")'):]
    s=sub(s,"profile='rr-on'","profile='native-U'")
    s=sub(s,'    (kit/\'fault.sh\').write_bytes',"""    t='cp payload "$data/payload"'
    b.check(g.read_text().count(t)==1,'fixture')
    g.write_text(g.read_text().replace(t,t+'\\n'+(here/'buffer.sh').read_text()))
    (kit/'fault.sh').write_bytes""")
    p.write_text(s)
    shutil.copyfile(HERE/'md.sh',dest/'buffer.sh')
    shell=dest/'retry.sh'
    lines=shell.read_text().splitlines(True)
    shell.write_text(''.join(line for line in lines if '"$sel"' not in line
                             and not line.startswith('sel=')))


def boot(root, inputs, dest, mode):
    out=dest/mode
    out.mkdir(parents=True,mode=0o700)
    pins=build(root,inputs/mode,dest/'scratch',out)
    (out/'build.json').write_text(json.dumps(pins,sort_keys=True,indent=2)+'\n')
    prepare(out/'runner',pins['kernel'])
    lab=root/'out'
    suite=lab/'worktrees/raid1-opt-02/tools/raid1-opt-02/guest'
    sp.run([sys.executable,'-B',out/'runner/retry.py',lab,suite,out,out/'run'],check=True)


STAGES = (('healthy','idle',0),('check','check',0),('degraded','idle',1),
          ('recover','recover',1),('restored','idle',0))
PAYLOAD='13075fc05c7ca998f5bae152157908855ed28ce2ad29928af69e78b57ed02f38'
BIG='83f54a0d1be4eb2c3156baee703a88e3bda1ee710dfa3cb4322264db10f8780d'


def geometry(mode,events):
    residue=64 if mode.startswith('E') else 32
    expected=[[4128,4160,4288-residue]]
    for base in range(4288,4864,128):
        expected.append([base-residue,base,base+128-residue])
    return expected,([[p,32] for p in range(3968,4160,32)]+
                     [[p,128] for p in range(4160,4864,128)])


def markers(text, mode, wide=geometry):
    result=check_console(text,'native-U',0,True,True)
    require('NEGATIVE-SHA\n' in text and 'NEGATIVE-ABI\n' in text and
            'IDENTITY LDMIA-U\n' in text,'module')
    bbl=text.split('\nbad_blocks\n')[1].split('unacknowledged_bad_blocks')[0]
    result['bbl_sector_count_pairs']=[list(map(int,p.split())) for p in bbl.splitlines()]
    result['buffered']={}
    for phase,action,degraded in STAGES:
        require(f'GF-BEGIN {phase}\n' in text,'missing phase')
        text=text.split(f'GF-BEGIN {phase}\n',1)[1]
        end=f'GF-END {phase} {action} {degraded}\n'
        require(end in text,'state')
        body,text=text.split(end,1)
        require(BIG+'  -\n' in body and '320+0 records out' in body,'buffered digest')
        events=[(e,int(a),int(b),int(c)) for e,a,b,c in
                re.findall(r'^PLX \d+ (\w+) (\d+) (\d+) (\d+)$',body,re.M)]
        bio=[[a,b] for e,a,b,c in events if e=='bio']
        grow=[[a,b,c] for e,a,b,c in events if e=='grow']
        completed=[a for e,a,b,c in events if e=='end' and not b]
        require(sorted(completed)==list(range(3968,4864,16)),'endio coverage')
        if phase in ('healthy','restored'):
            expected,requests=wide(mode,events)
            require(grow==expected and bio==requests,phase)
        else:
            require(not grow and bio==[[p,32] for p in range(3968,4864,32)],phase)
        result['buffered'][phase]=dict(sync_action=action,degraded=degraded,
                                      grants=grow,bio_page_count_pairs=bio,sha256=BIG)
    return result


def reduce(out,mode,wide=geometry):
    trial=out/'run/fault0'
    pins=json.loads((out/'build.json').read_text())
    opts=json.loads((out/'run/options.json').read_text())
    start=json.loads((trial/'start.json').read_text())
    require(json.loads((trial/'end.json').read_text())==
            {name:digest(trial/name) for name in ('console','start.json')},'closure')
    require(opts['nic']=='none' and opts['controller']=='virtio-scsi-pci,id=fixture'
            and opts['bus_disks']==5 and 'opt01.synthetic=1' in opts['cmdline'].split(),'scope')
    require(opts['rule']==rule('read',34816,'on') and
            opts['spare_rule']==rule('write',34816,'off'),'rules')
    require(start['boot']['kernel']==opts['kernel']==pins['kernel']==digest(out/'zImage')
            and start['boot']['root_md']==P1 and pins['config']==CFG and pins['md']==RAID1,'guest')
    kit=start['kit']
    require(kit['raid1.ko']==MOD and kit['note']==NOTE and kit['payload']==PAYLOAD and
            kit['fault.sh']==digest(out/'runner/retry.sh') and
            digest(out/'runner/buffer.sh')==digest(HERE/'md.sh'),'kit')
    text=(trial/'console').read_bytes().decode().replace('\r','')
    checks=markers(text,mode,wide)
    first=checks['buffered']['healthy']['grants'][0][0]
    negatives=['I/O error, dev sdb','rescheduling sector 32768','I/O error, dev sdd',
               '32768 128','BAD-RANGE-OK','SYNC 0 0','MEMBER sdc','REPLACEMENT-OK',
               'GF-END recover','GF-END check','GF-END degraded',BIG,f'grow {first}',
               'GF-END restored','VERIFIED LDMIA-U']
    for witness in negatives:
        require(witness in text,witness)
        try:
            markers(text.replace(witness,'missing',1),mode,wide)
        except ValueError:
            continue
        raise ValueError('accepted omission '+witness)
    sources=['runner/retry.py','runner/retry.sh','runner/read.c','runner/buffer.sh',
             'run/trace','run/options.json','run/fault0/start.json','run/fault0/end.json',
             'run/fault0/console']
    return dict(build=pins,boot=start['boot'],checks=checks,rejected_omissions=negatives,
                inputs={str(f):digest(out/f) for f in sources})


if __name__=='__main__':
    if sys.argv[1]=='boot':
        require(sys.argv[5] in CASES,'case')
        boot(*(Path(s).resolve() for s in sys.argv[2:5]),sys.argv[5])
    elif sys.argv[1]=='report':
        top=Path(sys.argv[2])
        print(json.dumps(dict(profile='ARM926 Virtio-SCSI MD 1.0 LDMIA-U',module=MOD,note=NOTE,
                              observations={k:reduce(top/k,k) for k in CASES}),
                         indent=2,sort_keys=True))
    else:
        raise ValueError('boot or report')
