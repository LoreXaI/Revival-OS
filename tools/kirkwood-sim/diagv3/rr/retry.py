"""Re-use OPT-01/02's disposable synthetic QEMU harness. No networking."""
from pathlib import Path
import hashlib, os, sys, subprocess
from types import SimpleNamespace
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
here = Path(__file__).resolve().parent
lab, guest, images, out = [Path(p).resolve() for p in sys.argv[1:5]]
if sha(guest/'launch.py')!='c3918335477d9c2f48548132616688b0b1e0bbb2e16dd2ce2d8e0626ccf796b0':
    raise ValueError('launcher')
sys.path.insert(0,str(guest))
import launch as l
b=l.base
b.check(sha(b.HERE/'run.py')=='6a76c359d0218293a89ac3c816d4a86f23781278d0f2f0c479bc3323f025280f','fixture')
work=lab/'lab-results/raid1-opt-01/c'
p=b.inputs(lab,work)
l.src=lab/'lab-results/raid1-opt-02/c/kit'
os.umask(0o077)
out.mkdir()
b.pexpect=SimpleNamespace(spawn=l.exact,EOF=b.pexpect.EOF)
p['kernel']=images/'zImage'
builtin=len(sys.argv)>5
if builtin:
    b.check(len(sys.argv)==6 and sha(p['kernel'])==sys.argv[5], 'guest V3')
else:
    b.check(sha(p['kernel'])=='c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e','kernel')
    b.check(sha(images/'raid1.ko')=='1a71018cd335ea549ca9db9c871fda65013bfabafde20dbfba6631cf243237c5','RR-LBA')

def install(folder,p,tag,mode,case,work):
    image,_=l.setup(folder,p,tag,mode,case,work)
    kit=folder/'kit'
    g=kit/'guest.sh'
    b.check(sha(g)=='45086baa6caf450746a2f09dc6d75101af7447d0998f082b2dd13a5e917be3bb','shell')
    if builtin:
        s=g.read_text().replace('6.12.119-opt01','6.12.119')
        g.write_text(s[:s.index('if test "$level" = raid1; then')]+
                     'test -r /sys/module/raid1/parameters/read_region_kb\n'+s[s.index('step=1'):])
    else:
        raw=(images/'raid1.ko').read_bytes()
        (kit/'raid1.ko').write_bytes(raw)
        (kit/'bad.ko').write_bytes(raw.replace(b'6.12.119-opt01',b'6.12.119-wrong'))
        (kit/'expected').write_text(sha(images/'raid1.ko')+'  raid1.ko\n')
        (kit/'note').write_bytes((images/'note').read_bytes())
    g.write_text(g.read_text().replace("    mdadm --create", """    for disk in sdb sdc sdd; do
        echo 1 > /sys/block/$disk/queue/rotational
        grep -qx 1 /sys/block/$disk/queue/rotational
    done
    mdadm --create"""))
    if mode=='transition':
        g.write_text(g.read_text().replace('in fault[01])','in fault[01]|transition)'))
    (kit/'fault.sh').write_bytes((here/'retry.sh').read_bytes())
    subprocess.run([p["cc"],"-O2","-static","-Wall","-Wextra","-Werror",here/"read.c","-o",kit/"read"],check=True)
    manifest={f.name:sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in manifest.items()))
    image.unlink()
    subprocess.run(['mkfs.ext4','-qF','-d',kit,image,'16M'],check=True,stdout=subprocess.DEVNULL)
    return image,manifest

b.setup=install
for mode in os.getenv('RR_CASES','fault0 fault1 transition').split():
    b.check(mode in ['fault0','fault1','transition'], 'case')
    b.check(not (out.parent/'STOP').exists(),'stop')
    directory=out/mode
    b.boot(p,b.CASES[1],'LDMIA-U',mode,directory,work)
    log=(directory/'console').read_text()
    marks=['DEGRADED-OK','RECOVER-READ'] if mode=='transition' else ['REDIRECT-OK']
    b.check(all(log.count(t)==1 for t in marks+['RR-RETURN']),'coverage')
    print('PASS',mode,sha(directory/'end.json'),flush=True)
