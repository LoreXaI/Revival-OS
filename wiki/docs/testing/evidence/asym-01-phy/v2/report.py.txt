"""Recompute rates and contrasts from compact GE0 rows. Standard library only."""
import json
from pathlib import Path
import sys
from math import isclose

def need(ok):
    if not ok:
        raise ValueError('inconsistent observation')

def report(d):
    rows=d['rows']
    need([r['mode'] for r in rows]=='base scan scan base full copy trunc splice splice trunc copy full'.split())
    diffs={}
    for x,y in [('scan','base'),('full','copy'),('copy','trunc'),('splice','trunc')]:
        u,v=([r['process_ms_MiB'] for r in rows if r['mode']==k] for k in (x,y))
        diffs[x+'-'+y]=[round(a-b,6) for a,b in zip(u,v)]
    rx=[]
    for r in rows:
        mode=r['mode']
        need(r['timing_eligible'] and r['full_match'] is (mode=='full'))
        if mode in ('base','scan'):
            continue
        need(r['elapsed_ms']>r['first_block_ms']>0)
        speed=256000/r['elapsed_ms']
        steady=255937.5/(r['elapsed_ms']-r['first_block_ms'])
        need(isclose(speed,r['delivered_MiB_s']) and isclose(steady,r['steady_MiB_s']))
        cpu=r.get('frame',{}).get('busy_ticks')
        s=r['tcp'].get('sender') or {}
        retrans=s.get('delta',{}).get('total_retrans')
        if retrans is not None:
            need(retrans*4==s['retrans_per_GiB'])
        rx.append(dict(mode=mode,verified=r['full_match'],MiB_s=round(speed,3),
                       steady_MiB_s=round(steady,3),busy_ms_MiB=None if cpu is None else cpu*10/256,
                       retrans_per_GiB=None if retrans is None else retrans*4,
                       drained=s.get('drained'),p99_ms=r['gap_ms']['99'],max_ms=r['gap_ms']['100']))
    order='rpc xdr128 rpc112 xdr112 continuous m0 m8 m12 m16 m20 m24 m28 half matched packed pages112 xdrpages pages'.split()
    copy={}
    need([row['mode'] for row in d['copies']]==order+order[::-1])
    for row in d['copies']:
        need(row['cpu_ns']>0 and row['wall_ns']>0)
        copy.setdefault(row['mode'],[]).append(round(row['cpu_ns']/16000000,6))
    return dict(copy_cpu_ms_MiB=copy,rx=rx,difference_ms_MiB=diffs)

if __name__=='__main__':
    print(json.dumps(report(json.loads(Path(sys.argv[1]).read_bytes())),sort_keys=True,indent=2))
