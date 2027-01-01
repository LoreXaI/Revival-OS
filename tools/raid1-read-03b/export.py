"""Export versioned hashes, timings and counters only; keep firmware private."""
import gzip
import json
import runpy
import subprocess as sp
import sys
from pathlib import Path
from hashlib import sha256
from reduce import reduce, ref

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'raid1-read-03'
report=runpy.run_path(str(OLD/'build_report.py'))['report']

def write(out, name, data):
    text=json.dumps(data,indent=2,sort_keys=True)+'\n'
    if any(v in text for v in ('/home/','/dev/','/tmp/','/run/')):
        raise ValueError(name)
    (out/(name+'.json')).write_text(text)

def failure(folder):
    run=folder/'run'
    raw=(run/'console').read_bytes()
    lines=[x.strip() for x in raw.decode().splitlines() if x.strip()]
    if 'FINISH rc=1' not in lines or not any(x.startswith('FAIL line') for x in lines):
        raise ValueError(folder)
    return dict(console=sha256(raw).hexdigest(),start=sha256((run/'start.json').read_bytes()).hexdigest(),
                probe=sha256((folder/'probe.c').read_bytes()).hexdigest(),
                observations=[x for x in lines if x.startswith(('FAIL line','RA ','AUTOMATIC ','FINISH rc='))])

def export(root,out):
    out.mkdir(parents=True,exist_ok=False)
    groups=[
        ('pilot','.', 'local nfs back one less release stress'),
        ('near0','extra','near far dual stress7 hot'),
        ('wide','final','confirm opposite hot auto edges dual stress7'),
        ('compact0','standalone','mini flip cuts dual8 stress8'),
        ('compact','micro/tests','auto cuts dual8 stress8 qualify')]
    runs={name:{d:reduce(root/sub/d) for d in cases.split()} for name,sub,cases in groups}
    write(out,'guest',dict(runs=runs,words=ref['WORDS'],
        units='KiB; pages 4096 B; read_merge_sector per member, 512 B sectors; time_us; ticks HZ100; VM before and after; NET_TX/RX softirq counts; tcp_delta segments; grant sizes nominal only'))
    write(out,'failures',dict(early= failure(root/'extra/edges'),phase=failure(root/'standalone/auto')))
    series=root/'finalseries'
    pack={}
    for name,pair,keeper in [('wide','final','final/confirm'),('compact','micro','micro/tests/qualify')]:
        build=report(root/pair, root/keeper,series)
        build['modes']=[0,1,3,4,8] if name=='compact' else [0,1,3,4,5,6,7]
        pack[name]=dict(build=build,audit=json.loads((root/pair/'audit.json').read_bytes()))
    write(out,'kits',pack)
    write(out,'objects',json.loads((root/'finalsize.json').read_bytes()))
    for patch in sorted(series.glob('*.patch')):
        with (out/(patch.name+'.gz')).open('wb') as f:
            with gzip.GzipFile(filename='',mode='wb',fileobj=f,mtime=0) as z:
                z.write(patch.read_bytes())
    for name,options in [('complexity',[series]),('precedents',[])]:
        data=sp.check_output([sys.executable,'-B',HERE/(name+'.py'),*options])
        (out/(name+'.json')).write_bytes(data)

if __name__=='__main__':
    export(*[Path(p).resolve() for p in sys.argv[1:]])
