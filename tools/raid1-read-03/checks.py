"""Portable replay of the published RAID1-READ-03 discriminants."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from rca117 import reduce_events
from reduce import KERNEL, PILOT, P1_ID, need

def replay(e):
    def read(name):
        return json.loads((e/(name+'.json')).read_bytes())
    raw=gzip.decompress((e/'bridge3.csv.gz').read_bytes())
    need(json.loads(json.dumps(reduce_events(raw)))==read('rca117'))
    kit=read('build')
    audit=read('audit')
    for patch,digest in kit['series'].items():
        if patch.endswith('.patch'):
            need(sha256(gzip.decompress((e/(patch+'.gz')).read_bytes())).hexdigest()==digest)
    need(kit['p1']==kit['return_p1']==audit['p1']==P1_ID)
    need(kit['forward']==audit['forward'] and kit['rollback']==audit['rollback'])
    need(kit['rootfs_identical'] and kit['compared_modules']==50 and not kit['usb_write'])
    need(not kit['signed_for_device'] and not kit['device_authorized'])
    need(audit['negative_controls']==60 and len(audit['simulations'])==4)
    for result in audit['simulations'].values():
        need(result['interrupted_recovery_cases']==258)
    runs=read('guest')['runs']
    cache=read('cache-public')['runs']
    need(not runs.keys() & cache.keys())
    runs.update(cache)
    for k,r in runs.items():
        need(r['boot']['root_md']==P1_ID)
        need(r['boot']['kernel']==(PILOT if k=='long2' else KERNEL))
        for d in r['doses']:
            if 'final' not in d:
                continue
            f=d['final']
            need(f['mode']==d['mode'] and f['version']==3 and not f['conflicts'])
            pts=d['checkpoints_kib_grants']
            need(pts[-1]==[d['kib'],f['grants']])
            need(all(a[0]<b[0] and a[1]<=b[1] for a,b in zip(pts,pts[1:])))
            if k=='short1':
                need(f['grants']==0)
    for name in ('long4','reverse1'):
        for d in runs[name]['doses']:
            f=d['final']
            if d['service']=='local':
                need(f['grants']>0 and f['last']>262144+117*256)
            elif d['mode']==4:
                need(f['resumes']>0 and f['grants']>dict(d['checkpoints_kib_grants'])[117*1024])
    for name in ('cache1','less1'):
        a,b=cache[name]['doses']
        need(a['final']['grants']<b['final']['grants'])
        def first(x):
            z=x['cache'][0]
            return next(t[0] for t in x['cache'] if t[1:3]!=z[1:3])
        need(first(a)<first(b))
    for k in ('stress1','tight1','severe1'):
        md,mem,err=runs[k]['doses']
        need(md['states'][0][15]>0 and not md['states'][0][4])
        need(err['states'][0][4]==0 and err['states'][1][4]>0)
        if k=='severe1':
            need(mem['states'][0][13]>0 and mem['states'][0][4]==0 and mem['states'][1][4]>0)
    need(runs['dual1']['doses'][0]['states'][-1][7]==1)
    need(runs['keeper1']['kit']['hold']==kit['controller'])
    print('PASS',len(runs),'boots',sum(len(r['doses']) for r in runs.values()),'cases')

if __name__=='__main__':
    replay(Path(sys.argv[1]) if len(sys.argv)>1 else
           Path(__file__).resolve().parents[2]/'wiki/docs/testing/evidence/raid1-read-03/v1')
