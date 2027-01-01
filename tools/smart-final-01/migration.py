"""Six actual ARM926 boots with synthetic SMART and a persistent disposable p2."""
from pathlib import Path
import hashlib, json, os, re, shutil, subprocess as sp, sys

HERE = Path(__file__).resolve().parent
LAB, DEST, JOINT, RECOVERY, RAM = (Path(f).resolve() for f in sys.argv[1:6])
BASE = LAB/'lab-results/raid1-bbl-02/a/v2/candidate.ext4'
ORIGINAL = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
os.umask(0o077)
def digest(b):
    return hashlib.sha256(b).hexdigest()
def check(ok, what):
    if not ok:
        raise ValueError(what)
def cat(img, path):
    return sp.check_output(['debugfs','-R','cat '+path,str(img)],stderr=sp.DEVNULL).decode()

def boot(name, img, index, state):
    dest = DEST/name
    extra = dest/'extra'
    extra.mkdir(parents=True)
    shutil.copyfile(HERE/'turn.sh',extra/'turn.sh')
    if name == 'start':
        pins = json.loads((RAM/'pins.json').read_text())
        check(pins['profile']=='pause' and pins['p1']==ORIGINAL and list(pins['items'])==['item0'], 'scope')
        k,mode,ref,new = pins['items']['item0']
        for f,pin in [('item0',new),('keeper',pins['keeper'])]:
            check(digest((RAM/f).read_bytes())==pin, f)
            shutil.copyfile(RAM/f,extra/f)
        check(k=='/usr/sbin/revival-storage-maintenance' and
              all(digest(cat(p,k).encode())==new for p in (JOINT,RECOVERY)), 'common scheduler')
        (extra/'slots').write_text(f'item0 {mode} {k} {ref}\n')
        arm = (HERE/'check-ram.sh').read_text().split('printf x >>item0')[0]
        (extra/'arm.sh').write_text(arm+'''
./keeper 120 <input >log &
owner=$!
exec 7>input
await_line READY
printf A >&7
await_line ARMED
''')
    cmd = dest/'body.sh'
    cmd.write_text(f'sh -eu /mnt/turn.sh {name} {index}\n')
    src = HERE.parent/'raid1-bbl-02/md/guest.py'
    sys.path.insert(0,str(src.parent))
    env = dict(__file__=str(src),__name__='lab',state=state)
    pin = digest(img.read_bytes())
    code = src.read_text()
    for before, after in [
        ('2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40',pin),
        ('size+(2<<20),[(0x83,2048,size//512)]',
         'size+(26<<20),[(0x83,2048,size//512),(0x83,2048+size//512,49152)]'),
        ('shutil.copyfileobj(src,out)', '''shutil.copyfileobj(src,out)
                out.write(state.read_bytes())
            os.link(disk, dest/'usb')'''),
        ('file={disk},if=scsi,format=raw,readonly=on','file={disk},if=scsi,format=raw')]:
        check(code.count(before)==1, before)
        code = code.replace(before,after)
    exec(compile(code,str(src),'exec'),env)
    env['boot'](LAB,LAB/'worktrees/raid1-opt-02',img,dest/'run',cmd,extra=extra,partitioned=True)
    wire = dest/'run/usb'
    with wire.open('rb') as f:
        mbr = digest(f.read(1<<20))
        check(digest(f.read(128<<20))==pin,'root changed')
        p2 = dest/'p2.ext4'
        p2.write_bytes(f.read(24<<20))
    wire.unlink()
    sp.run(['e2fsck','-fn',p2],check=True,stdout=sp.DEVNULL)
    log = (dest/'run/console').read_bytes()
    check(f'MIGRATION {name} PASS'.encode() in log,'guest verdict')
    bootid, = re.findall(r'BOOT-ID ([a-f0-9-]{36})',log.decode(errors='replace'))
    journal = {key:cat(p2,'/storage-maintenance-journal/'+key+'-smart-long').rstrip('\n')
               for key in ('pause','park','members','plan','coverage')}
    calls = cat(p2,'/fixture-starts').splitlines()
    check(calls==(['sdb','sdc'] if name in ('lost','return') else ['sdb']),calls)
    return dict(p1=pin,p2=digest(p2.read_bytes()),mbr=mbr,boot=bootid,journal=journal,starts=calls,
                bind=re.findall('BIND ([0-9a-f]{64})',log.decode(errors='replace')),console=digest(log))

if __name__ == '__main__':
    check(digest(BASE.read_bytes())==ORIGINAL,'base')
    for f in (JOINT,RECOVERY):
        check(digest(f.read_bytes())==json.loads((f.parent/'p1.json').read_text())['p1'],'p1')
    DEST.mkdir()
    uuid = cat(BASE,'/etc/revival/state-uuid').strip()
    check(re.fullmatch('[a-f0-9-]{36}',uuid),'state')
    state = DEST/'empty'
    sp.run(['mkfs.ext4','-qF','-U',uuid,state,'24M'],check=True)
    sp.run(['debugfs','-w','-R','sif / mode 040700',state],check=True)
    rows = {}
    for i,(name,root) in enumerate([('start',BASE),('cut',JOINT),('protect',RECOVERY),
                                  ('resume',JOINT),('lost',JOINT),('return',BASE)]):
        row = rows[name] = boot(name,root,i,state)
        state = DEST/name/'p2.ext4'
        (DEST/'report.json').write_text(json.dumps(rows,indent=2)+'\n')
        check(len({r['boot'] for r in rows.values()})==i+1,'boot')
        check(row['mbr']==rows['start']['mbr'],'partition table')
        print(name,row['starts'],row['boot'],flush=True)
