"""Replay the archived disposable functional and fault fixtures on an opt-in module."""
from pathlib import Path
import hashlib
import os
import sys
import subprocess
from types import SimpleNamespace
G=Path(os.environ['G'])
lab=Path(os.environ['R'])/'out'
if hashlib.sha256((G/'launch.py').read_bytes()).hexdigest()!='c3918335477d9c2f48548132616688b0b1e0bbb2e16dd2ce2d8e0626ccf796b0':
    raise ValueError('launcher')
sys.path.insert(0,str(G))
import launch as l

b=l.base
work=lab/'lab-results/raid1-opt-01/c'
p=b.inputs(lab,work)
src=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
l.src=lab/'lab-results/raid1-opt-02/c/kit'
os.umask(0o077)
out.mkdir(exist_ok=True)
b.pexpect=SimpleNamespace(spawn=l.exact,EOF=b.pexpect.EOF)
p['kernel']=src/'zImage'


def install(folder,p,tag,mode,case,work):
    image,manifest=l.setup(folder,p,tag,mode,case,work)
    if case[0]!='raid1':
        return image,manifest
    kit=folder/'kit'
    raw=(src/'raid1.ko').read_bytes()
    b.check(raw.count(b'6.12.119-opt01')==1,'ABI')
    (kit/'raid1.ko').write_bytes(raw)
    (kit/'bad.ko').write_bytes(raw.replace(b'6.12.119-opt01',b'6.12.119-wrong'))
    (kit/'expected').write_text(b.sha(src/'raid1.ko')+'  raid1.ko\n')
    (kit/'note').write_bytes((src/'note').read_bytes())
    g=kit/'guest.sh'
    pre='    echo "IDENTITY $tag"'
    end='echo "VERIFIED'
    s=g.read_text()
    b.check(s.count(pre)==s.count(end)==1,'fixture')
    s=s.replace(pre,pre+'''
    sel=/sys/module/raid1/parameters/read_region_kb
    grep -qx 0 "$sel"
    echo 4096 >"$sel"
    grep -qx 4096 "$sel"
    echo SELECT-ARMED''').replace(end,'''echo COUNTER $(cat /sys/module/raid1/parameters/region_decisions)
echo 0 > "$sel"
grep -qx 0 "$sel"
echo SELECT-OFF
'''+end)
    if (src/'raid1.ko').read_bytes().find(b'region_decisions')<0:
        s=s.replace('echo COUNTER $(cat /sys/module/raid1/parameters/region_decisions)','if test -r /sys/module/raid1/parameters/region_decisions; then echo COUNTER $(cat /sys/module/raid1/parameters/region_decisions); fi')
    g.write_text(s)
    manifest={f.name:b.sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in manifest.items()))
    image.unlink()
    subprocess.run(['mkfs.ext4','-qF','-d',kit,image,'16M'],check=True,stdout=subprocess.DEVNULL)
    return image,manifest


b.setup=l.setup if os.environ.get('RR_REFERENCE')=='1' else install
for group in sys.argv[3:]:
    b.check(group in ('functional','writer','fault0','fault1','compat'),'mode')
    for num,case in enumerate(b.CASES if group=='compat' else [b.CASES[1]]):
        target=out/f'{group}-{num:02}'
        b.check(not target.exists() and not (out.parent/'STOP').exists(),'new output or stop')
        b.boot(p,case,'LDMIA-U',group,target,work)
        print('PASS',group,num,case,flush=True)
