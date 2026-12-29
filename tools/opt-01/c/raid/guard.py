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
    if mode in ('fault0','edge'):
        g=kit/'guest.sh'
        text=g.read_text()
        if mode=='edge':
            text=text.replace('opt=--bitmap=none','opt=--bitmap=internal')
            text=text.replace('mkfs.ext4 -q',"""cat "$md/bitmap/location"
test "$(cat "$md/bitmap/location")" != none
./edge edge
clean_check check
mkfs.ext4 -q""")
            text=text.replace('cp payload "$data/payload"',"""cp payload "$data/payload"
sync
grep MemAvailable /proc/meminfo
mount -t tmpfs -o size=170m tmpfs /tmp/mdadm
dd if=/dev/zero of=/tmp/mdadm/p bs=1M count=160
grep MemAvailable /proc/meminfo
echo 3 > /proc/sys/vm/drop_caches
dd if=payload of="$data/concurrent" bs=128K conv=fsync &
q=$!
cmp payload "$data/payload"
wait "$q"
sync
cmp payload "$data/concurrent"
grep MemAvailable /proc/meminfo
umount /tmp/mdadm
echo MIXED-OK""")
        else:
            text=text.replace('. /mnt/fault.sh', '. /mnt/retry.sh')
            (kit/'retry.sh').write_text("""echo 2 >/sys/block/sdb/device/timeout
for attr in /sys/block/sdb/device/scsi_disk/*/max_retries; do echo 0 > "$attr"; done
./edge fault
dmesg |grep -F 'I/O error, dev sdb, sector 34816 ' | grep READ
dmesg |grep -iE 'corrected|redirecting'
wait_done
grep -qx 0 "$md/degraded"
echo RETRY-OK
""")
        g.write_text(text)
        subprocess.run([p['cc'],'-O2','-static','-Wall','-Wextra','-Werror',HERE/'edge.c','-o',kit/'edge'],check=True)
    manifest={f.name:b.sha(f) for f in sorted(kit.iterdir()) if f.name!='checks'}
    (kit/'checks').write_text(''.join(f'{h}  {n}\n' for n,h in manifest.items()))
    image.unlink()
    subprocess.run(['mkfs.ext4','-qF','-d',kit,image,'16M'],check=True,stdout=subprocess.DEVNULL)
    return image,manifest
b.setup=setup
orig=b.FIX['mbr_disk']
assert b.CASES[5]==('raid1',2,'1.2')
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
    if mode=='edge':
        b.FIX['mbr_disk']=lambda f,sz,parts: orig(f,132*b.M,parts[:2]+[(0xfd,2048,256*1024)])
    else:
        b.FIX['mbr_disk']=orig
    b.boot(p,b.CASES[2+3] if mode=='edge' else b.CASES[1],'LDMIA-U',mode,target,work)
    log=(target/'console').read_text()
    if mode=='smoke':
        b.check(log.count('DOSE ')==rounds*8,'doses')
        b.check(log.count('OPT ')==((8*rounds+1)*6 if variant.startswith('probe') else 0),'observer')
    print('PASS',name)
