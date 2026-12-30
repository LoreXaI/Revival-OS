"""Disposable guest only, from archived RAID1-OPT-02. Launch without interfaces."""
from pathlib import Path
import sys, os, subprocess, hashlib, re
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
lab=Path(os.environ['R'])/'out'
G=Path(os.environ['G'])
if hashlib.sha256((G/'launch.py').read_bytes()).hexdigest() != 'c3918335477d9c2f48548132616688b0b1e0bbb2e16dd2ce2d8e0626ccf796b0':
    raise ValueError('archived launcher required')
sys.path.insert(0,str(G))
import launch as l
b=l.base
work=lab/'lab-results/raid1-opt-01/c'
p=b.inputs(lab,work)
b.pexpect=SimpleNamespace(spawn=l.exact,EOF=b.pexpect.EOF)
os.umask(0o077)

def setup(folder,p,tag,mode,case,work):
    image,_=l.setup(folder,p,tag,mode,case,work)
    kit=folder/'kit'
    g=kit/'guest.sh'
    orig=g.read_text()
    assert orig.count('if test "$mode" = services; then . /mnt/services.sh; fi')==1
    cmd='cp payload "$data/payload"'
    assert orig.count(cmd)==1
    g.write_text(orig.replace(cmd,cmd+'\n/mnt/receive make\nchmod 644 "$data/big"'))
    (kit/'services.sh').write_text((HERE/'traffic.sh').read_text().replace('@ORDER@',order))
    subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror', '-DFAST' if kernel in ('native','p64') else '-UFAST','-I',os.environ['T'],HERE/'receive.c','-o',kit/'receive'],check=True)
    src=Path(os.environ['O'])/'http'
    files=[src/'libs'/n for n in ('lib/ld-linux.so.3','lib/libc.so.6','lib/libatomic.so.1','usr/lib/libcrypto.so.3','usr/sbin/lighttpd')]
    files += [src/'light.ref',src/'light.alt',Path(os.environ['P'])/'media/media']
    pins=dict(line.split()[::-1] for line in (HERE/'pins.txt').read_text().splitlines())
    for f in files:
        dest=kit/f.name
        dest.write_bytes(f.read_bytes())
        dest.chmod(0o755)
        b.check(b.sha(dest)==pins[f.name],f.name)
    manifest={f.name:b.sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in manifest.items()))
    image.unlink()
    subprocess.run(['mkfs.ext4','-qF','-d',kit,image,'32M'],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

b.setup=setup
disk=b.FIX["mbr_disk"]
def larger(file,amount,parts):
    assert amount==68*b.M and parts[-1]==(0xfd,2048,128*1024)
    disk(file,324*b.M,parts[:-1]+[(0xfd,2048,640*1024)])
def extended(*args,**kw):
    return l.exact(*args,**dict(kw,timeout=580))

for req in sys.argv[1:]:
    name,kernel,order=req.split(':')
    b.check(re.fullmatch(r'[A-Za-z0-9_-]+',name) and not Path(name).exists(),'new output')
    b.check(kernel in ('native','d16','p64','dp32','dp64','dp128'),'kernel profile')
    b.check(order in ('up','down','wide','rev','mini','focus','back','ac','ca'),'order')
    b.check(not (Path.cwd()/'STOP').exists(),'STOP')
    l.src=lab/'lab-results/raid1-opt-02/c/kit'
    p['kernel']=l.src/'native'
    b.check(b.sha(p['kernel'])==l.PINS['native'],'kernel')
    if kernel!='native':
        p['kernel']=Path(os.environ['O'])/kernel/'native'
    target=Path(name).resolve()
    b.FIX['mbr_disk']=larger
    b.pexpect.spawn=extended
    b.boot(p,b.CASES[1],'LDMIA-U','services',target,work)
    print('PASS',name)
