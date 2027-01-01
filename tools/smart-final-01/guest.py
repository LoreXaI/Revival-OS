"""Use the BBL-02 ARM926 fixture, pinned to the release root or a staged derivative."""
import sys, os, hashlib, shutil
from pathlib import Path
here = Path(__file__).resolve().parent
lab, dest, binary, fixtures, builtin = map(lambda x:Path(x).resolve(),sys.argv[1:6])
os.umask(0o077)
kit=dest/'extra'
kit.mkdir(parents=True, exist_ok=False)
for f in ('count.so','reply.so'):
    shutil.copyfile(fixtures/f,kit/f)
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
exec(compile(fixture.read_text().replace('2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40',sha(img)),str(fixture),'exec'),env)
env['boot'](lab, lab/'worktrees/raid1-opt-02',img,dest/'run',here/'guest.sh',extra=kit)
