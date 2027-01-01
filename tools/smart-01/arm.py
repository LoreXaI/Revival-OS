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


def run(lab, dest, dbbuild=None, adaptive=None):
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
    from power import build
    (kit/'measure.sh').write_bytes((here/'measure.sh').read_bytes())
    db = sp.check_output(['debugfs','-R','cat /usr/share/smartmontools/drivedb.h',img], stderr=sp.DEVNULL)
    start = db.index(b'  { "DEFAULT",')
    entry = db[start:db.index(b'\n  },\n',start)+6]
    verify(entry,'480b7f4a97911156bd67ae09726c41557f0d779265ee0fd4e2e15c97deb21a6f','DEFAULT')
    (kit/'default.h').write_bytes(entry)
    with tempfile.TemporaryDirectory() as d:
        build(kit, Path(d))

        for name in ('reply.c','smart-data.h'):
            (Path(d)/name).write_bytes(archived(opt,'tools/opt-04/startup/'+name))
        # Exercise the same 512 bytes for smartctl and our decoder.
        hdr = Path(d)/'smart-data.h'
        text = hdr.read_text().replace('p[370]=1;', 'p[370]=1; p[372]=2; p[373]=255; p[375]=105; p[376]=1;')
        text = text.replace('    return DATA;', """
    const char *bad=getenv("BAD");
    if (bad && c[4]==0xd0) {
        if (!strcmp(bad,"io")) { errno=EIO; return -1; }
        if (!strcmp(bad,"checksum")) p[511]^=1;
        if (!strcmp(bad,"short")) memset(p+300,0,212);
        if (!strcmp(bad,"resid")) io->resid=1;
        if (!strcmp(bad,"status")) io->status=2;
    }
    return DATA;""")
        text = text.replace('p[510]=0xa5;', """
        const char *model=getenv("MODEL"), *fw=getenv("FW");
        if (model) {
            for(unsigned k=0;k<40;k++) p[54+(k^1)]=k<strlen(model)?model[k]:' ';
            for(unsigned k=0;k<8;k++) p[46+(k^1)]=k<strlen(fw)?fw[k]:' ';
        }
        p[510]=0xa5;""").replace('p[363]=0xf7;', 'p[363]=getenv("BAD") && !strcmp(getenv("BAD"),"samsung")?0xf0:0xf7;')
        hdr.write_text(text)
        sp.run([os.environ['CC'], '-Wall','-Werror','-shared','-fPIC','-DSMART_DATA',
                Path(d)/'reply.c','-o',kit/'reply.so'],check=True)
    if dbbuild:
        from db import setup
        setup(kit,img,dbbuild)
        path=kit/'measure.sh'
        path.write_text(path.read_text().split('for order in ')[0]+'. /mnt/db.sh\n')
    if adaptive:
        (kit/"adaptive").write_bytes(Path(adaptive).read_bytes())
        (kit/"profiles.sh").write_bytes((here/"profiles.sh").read_bytes())
        path.write_text(path.read_text().replace(". /mnt/db.sh", ". /mnt/profiles.sh"))
    env['boot'](lab, lab/'worktrees/raid1-opt-02', img, dest/'run', here/'guest.sh', extra=kit)


if __name__ == '__main__':
    run(*sys.argv[1:])
