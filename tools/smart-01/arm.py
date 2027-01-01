"""Private lab only. Isolated VersatilePB and the same BBL-02 p1, no physical ATA."""
import hashlib
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
src = here.parents[1]/'buildroot/full-system'
sys.path.insert(0, str(src/'storage-health-native'))
from generate import generate, verify
p1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
baseline = '0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52'
opt = '57502cc2a34a9f1dad0ee3502554d20d5699aa83'


def archived(commit, path):
    return sp.check_output(['git', 'show', commit + ':' + path], cwd=here)


def run(lab, dest):
    os.umask(0o077)
    lab, dest = Path(lab).resolve(), Path(dest).resolve()
    img = lab/'lab-results/raid1-bbl-02/a/v2/candidate.ext4'
    fixture = here.parent/'raid1-bbl-02/md/guest.py'
    sys.path.insert(0, str(fixture.parent))
    env = dict(__file__=str(fixture), __name__='fixture')
    stock = '2dbe2c52c5c21eb3ade86d76ad8b437a37fbd554ca72ee1824c2f8e4efd19a40'
    code = fixture.read_text()
    if code.count(stock) != 1:
        raise ValueError('guest pin')
    exec(compile(code.replace(stock, p1), str(fixture), 'exec'), env)
    kit = dest/'test'
    kit.mkdir(parents=True, exist_ok=False)
    generate(kit)
    (kit/"contract.sh").write_bytes((here/"contract.sh").read_bytes())
    paths = {'/usr/sbin/revival-storage-maintenance': 'storage-maintenance/revival-storage-maintenance',
             '/usr/sbin/revival-storage-health': 'revival-storage-health',
             '/usr/libexec/revival/health-compat.sh': None}
    with img.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest() != p1:
            raise ValueError('wrong p1')
    pins = {}
    for location, source in paths.items():
        name = Path(location).name
        old = sp.check_output(['debugfs','-R','cat '+location,img], stderr=sp.DEVNULL)
        if source:
            orig = archived(baseline, 'buildroot/full-system/'+source)
            verify(old, hashlib.sha256(orig).hexdigest(), name)
            (kit/name).write_bytes((src/source).read_bytes())
        else:
            verify(old,'e6f8fa5780a828ab80384e9442d050a5c8a52bc02a819eb9f338263cfad2b3de',name)
        (kit/('ref-'+name)).write_bytes(old)
        pins[location] = [hashlib.sha256(d).hexdigest() for d in (old,(kit/name).read_bytes())]
    import json
    (dest/'pins.json').write_text(json.dumps(pins, sort_keys=True, indent=2)+'\n')
    m = (kit/'revival-storage-maintenance').read_text()
    h = (kit/'health-compat.sh').read_text()
    (kit/'exchange').write_text(m[m.index('thermal_job()'):m.index('smart_log_result()')] +
                              h[h.index('job_record()'):h.index('load_confirmation()')])
    with tempfile.TemporaryDirectory() as d:
        for name in ('reply.c','smart-data.h'):
            (Path(d)/name).write_bytes(archived(opt,'tools/opt-04/startup/'+name))
        sp.run([os.environ['CC'], '-Wall','-Werror','-shared','-fPIC','-DSMART_DATA',
                Path(d)/'reply.c','-o',kit/'reply.so'],check=True)
    env['boot'](lab, lab/'worktrees/raid1-opt-02', img, dest/'run', here/'guest.sh', extra=kit)


if __name__ == '__main__':
    run(*sys.argv[1:])
