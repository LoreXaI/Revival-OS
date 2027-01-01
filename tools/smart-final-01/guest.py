"""Use the BBL-02 ARM926 fixture, pinned to the release root or a staged derivative."""
import sys, os, hashlib, shutil
from pathlib import Path
here = Path(__file__).resolve().parent
lab, dest, binary, fixtures, builtin = map(lambda x:Path(x).resolve(),sys.argv[1:6])
os.umask(0o077)
kit=dest/'extra'
kit.mkdir(parents=True, exist_ok=False)
shutil.copyfile(fixtures/'reply.so',kit/'reply.so')
if not os.environ.get('KEEPER'):
    shutil.copyfile(fixtures/'count.so',kit/'count.so')
    shutil.copyfile(binary,kit/'trial')
    shutil.copyfile(builtin,kit/'builtin')
fixture=here.parent/'raid1-bbl-02/md/guest.py'
sys.path.insert(0,str(fixture.parent))
base=lab/'lab-results/raid1-bbl-02/a/v2/candidate.ext4'
def sha(f):
    with open(f,'rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()
if sha(base)!='bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe':
    raise ValueError('baseline')
img=base
if len(sys.argv)>6:
    img=Path(sys.argv[6])
    if sha(img)!=sys.argv[7]:
        raise ValueError('trial')
if os.environ.get("UPDATE"):
    f=Path(os.environ["UPDATE"])
    if sha(f)!="5044e5affc3c2241c6fa496a9dbb2c91b82d8fdedca3c06047c3304f3b973471":
        raise ValueError("update")
    shutil.copyfile(f,kit/"update")
import subprocess as sp
(kit/'table').write_bytes(sp.check_output(['debugfs','-R','cat /usr/share/smartmontools/drivedb.h',base],stderr=sp.DEVNULL))
env=dict(__file__=str(fixture),__name__='fixture')
code=fixture.read_text().replace('2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40',sha(img))
script=here/'guest.sh'
admin=bool(os.environ.get("CHECK_ADMIN"))
if admin:
    if img==base: raise ValueError('admin requires an experimental root')
    signature=Path(os.environ["UPDATE"]+".raw.asc")
    if sha(signature)!="f01804a72de798de3203d75487ef471a95cdf78dbf4e79c0fa373a2c0e38c96e":
        raise ValueError('signature')
    shutil.copyfile(signature,kit/'update.asc')
    if 'OLD_ASC' in os.environ:
        old=Path(os.environ['OLD_ASC'])
        if sha(old)!='8485ced6f9c8ab624f05a4ef9e757613f4365de4c946cdd612c8c13e0487fbdb':
            raise ValueError('old')
        shutil.copyfile(old,kit/'old.asc')
        official=f.with_name("official.in")
        if sha(official)!='57ab903fbe7bf3ac2df7b2a1438c71db19d45daeef2042e777ccdfc2fb5f7fd9':
            raise ValueError('source')
        shutil.copyfile(official,kit/'official.in')
    import re
    uuid=sp.check_output(['debugfs','-R','cat /etc/revival/state-uuid',img],stderr=sp.DEVNULL).decode().strip()
    if not re.fullmatch('[a-f0-9-]{36}',uuid): raise ValueError("state")
    p2=dest/'blank.ext4'
    sp.run(['mkfs.ext4','-qF','-U',uuid,p2,'24M'],check=True)
    sp.run(['debugfs','-w','-R','sif / mode 040700',p2],check=True)
    code=code.replace("size+(2<<20),[(0x83,2048,size//512)]",
            "size+(26<<20),[(0x83,2048,size//512),(0x83,2048+size//512,49152)]")
    code=code.replace("shutil.copyfileobj(src,out)", """shutil.copyfileobj(src,out)
                out.write(p2.read_bytes())""").replace("file={disk},if=scsi,format=raw,readonly=on","file={disk},if=scsi,format=raw")
    env['p2']=p2
    script=dest/'joint.sh'
    script.write_text((here/'check-admin.sh').read_text()+(here/'guest.sh').read_text())
exec(compile(code,str(fixture),'exec'),env)
if os.environ.get('KEEPER'):
    import json
    ram=Path(os.environ['KEEPER'])
    pins=json.loads((ram/'pins.json').read_text())
    if img!=base or sha(ram/'keeper')!=pins['keeper']: raise ValueError('keeper')
    shutil.copyfile(ram/'keeper',kit/'keeper')
    with (kit/'slots').open('w') as f:
        for name,(path,mode,ref,new) in pins['items'].items():
            if sha(ram/name)!=new: raise ValueError(name)
            shutil.copyfile(ram/name,kit/name)
            print(name,mode,path,ref,file=f)
    shutil.copyfile(here/'check-ram.sh',kit/'check-ram.sh')
    script=dest/'ram.sh'
    script.write_text('sh -eu /mnt/check-ram.sh\n')
if os.environ.get("CHECK_ATA"):
    sp.run([sys.executable,here/"ata-fixture.py",kit],check=True)
    src=script.read_text()
    assert src.count('compare hit "$@"')==1
    script=dest/"ata.sh"
    script.write_text(src.replace('compare hit "$@"','compare hit "$@"\nsh -eu /mnt/ata-guest.sh'))
env['boot'](lab, lab/'worktrees/raid1-opt-02',img,dest/'run',script,extra=kit,partitioned=admin)
