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
    if suite in ('streambig','rabig'):
        cmd='cp payload "$data/payload"'
        assert orig.count(cmd)==1
        g.write_text(orig.replace(cmd,cmd+'\ni=0; while test "$i" -lt 33; do cat payload >> "$data/big"; i=$((i+1)); done; chmod 644 "$data/big"'))
    if suite=='rabig':
        src=g.read_text()
        g.write_text(src.replace('cp payload "$data/payload"', 'cp payload "$data/payload"\ncp payload "$data/other"\nchmod 644 "$data/other"'))
        subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'probe.c','-o',kit/'peer'],check=True)
    if suite=='duo':
        g.write_text(orig.replace('cp payload "$data/payload"', 'cp payload "$data/payload"\ncp payload "$data/other"\nchmod 644 "$data/other"'))
    (kit/'services.sh').write_text((HERE/('ra.sh' if suite=='rabig' else 'services.sh')).read_text().replace('@ORDER@',order).replace('@SUITE@',suite))
    subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',('-DSTEP=1048576u' if 'big' in suite else '-DSTEP=65536u'),HERE/'probe.c','-o',kit/'probe'],check=True)
    if suite=="guard":
        subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'guard.c','-o',kit/'guard'],check=True)
        with (kit/'services.sh').open('a') as f: f.write((HERE/'guard.sh').read_text())
    if suite.startswith("web"):
        for t in ("ref","alt"):
            (kit/("light."+t)).write_bytes((HERE/"http"/("light."+t)).read_bytes())
            (kit/("light."+t)).chmod(0o755)
        subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'http.c','-o',kit/'httpget'],check=True)
        suffix=(HERE/'http.sh').read_text().replace('@LIGHT@','alt ref' if 'reverse' in suite else 'ref alt')
        with (kit/'services.sh').open('a') as f: f.write(suffix)
    manifest={f.name:b.sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in manifest.items()))
    image.unlink()
    subprocess.run(['mkfs.ext4','-qF','-d',kit,image,'24M'],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

b.setup=setup
disk=b.FIX["mbr_disk"]
def larger(file,amount,parts):
    assert amount==68*b.M and parts[-1]==(0xfd,2048,128*1024)
    disk(file,324*b.M,parts[:-1]+[(0xfd,2048,640*1024)])
def extended(*args,**kw):
    return l.exact(*args,**dict(kw,timeout=300))

for req in sys.argv[1:]:
    name,kernel,order,suite=req.split(':')
    b.check(re.fullmatch(r'[A-Za-z0-9_-]+',name) and not Path(name).exists(),'new output')
    b.check(kernel in ('native','d16','p64','dp32','dp64','dp128'),'kernel profile')
    b.check(order in ('up','down','wide','rev','mini','focus','back','ac','ca'),'order')
    b.check(suite in ('read','big','duo','write','webbig','webbigreverse','guard','seq','streambig','rabig'),'suite')
    b.check(not (Path.cwd()/'STOP').exists(),'STOP')
    l.src=lab/'lab-results/raid1-opt-02/c/kit'
    p['kernel']=l.src/'native'
    b.check(b.sha(p['kernel'])==l.PINS['native'],'kernel')
    if kernel!='native':
        p['kernel']=Path(kernel).resolve()/'native'
    target=Path(name).resolve()
    b.FIX['mbr_disk']=larger if suite in ('streambig','rabig') else disk
    b.pexpect.spawn=extended if suite in ('streambig','rabig') else l.exact
    b.boot(p,b.CASES[1],'LDMIA-U','services',target,work)
    print('PASS',name)
