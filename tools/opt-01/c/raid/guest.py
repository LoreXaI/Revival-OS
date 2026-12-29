"""Use isolated ARM926 fixture of RAID1-OPT-02, input directories from lab."""
from pathlib import Path
import sys, os, subprocess, shutil, hashlib, json
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
lab=Path(os.environ['R'])/'out'
G=Path(os.environ['G'])
sys.path.insert(0,str(G))
import launch as l
b=l.base
work=lab/'lab-results/raid1-opt-01/c'
p=b.inputs(lab,work)
b.pexpect=SimpleNamespace(spawn=l.exact,EOF=b.pexpect.EOF)
def setup(folder,p,tag,mode,case,work):
    image,_=l.setup(folder,p,tag,mode,case,work)
    kit=folder/'kit'
    if mode=='smoke':
        g=kit/'guest.sh'
        text=g.read_text()
        assert text.count('cp payload "$data/payload"')==1
        g.write_text(text.replace('cp payload "$data/payload"', 'cp payload "$data/payload"\nsync\n./optio '+str(rounds)))
        subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'io.c','-o',kit/'optio'],check=True)
    manifest={f.name:b.sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in manifest.items()))
    image.unlink()
    subprocess.run(['mkfs.ext4','-qF','-d',kit,image,'16M'],check=True,stdout=subprocess.DEVNULL)
    return image,manifest
b.setup=setup
for req in sys.argv[1:]:
    name,variant,mode,n=req.split(':')
    rounds=int(n)
    b.check(not (Path.cwd()/'STOP').exists(),'STOP')
    l.src=Path(variant).resolve() if variant!='ref' else lab/'lab-results/raid1-opt-02/c/kit'
    pin=l.src/'pins' if variant!='ref' else G/'pins.sha256'
    l.PINS.update({f:h for h,f in (s.split() for s in pin.read_text().splitlines())})
    p['kernel']=l.src/'native'
    b.check(b.sha(p['kernel'])==l.PINS['native'],'kernel')
    target=Path(name).resolve()
    b.boot(p,b.CASES[1],'LDMIA-U',mode,target,work)
    log=(target/'console').read_text()
    if mode=='smoke':
        b.check(log.count('DOSE ')==rounds*8,'doses')
        b.check(log.count('OPT ')==((8*rounds+1)*6 if variant.startswith('probe') else 0),'observer')
    print('PASS',name)
