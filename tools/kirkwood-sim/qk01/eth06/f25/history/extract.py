"""Local optional extraction from preserved archives. Outputs only relative counters."""
from pathlib import Path
import json
from hashlib import sha256
import csv
import argparse

PERF='854ffe0076c92920441a01f37750d1635645154a8f65570c5e3c804de6c85017'


def check(cond, name):
    if not cond:
        raise ValueError(name)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def sources(root):
    m=root/'mem03-close/b/sessions'
    eth=root/'eth-06/b/samba'
    o=root/'sys-01/b/operational-v1'
    yield m/'m03c-solo-pilot-01/m03c-solo-pilot-01'
    yield from sorted((m/'m03c-solo-aa-01').glob('m03c-solo-aa-??-?'))
    yield from sorted((eth/'sessions/eth06-solo-diag-01').glob('eth06-solo-diag-01-??-?'))
    yield from sorted((eth/'accounting-standby/sessions/eth06-solo-accounting-01').glob('eth06-solo-accounting-01-?'))
    yield o/'ram-turn/sessions/sys01-e08-ram-01/guard'
    yield o/'resume-02/sessions/sys01-e08-ram-05'
    yield o/'resume-03/sessions/sys01-e08-standby-stock-01'
    yield o/'resume-05/sessions/sys01-e08-standby-r2-aa-01-1'
    yield o/'resume-06/sessions/sys01-e08-standby-perf-aa-01-1'


def take(p, row):
    files=(p/'endpoint-pair.json',p/'get.csv')
    check([sha(x) for x in files]==[row['endpoints_sha256'],row['trace_sha256']],row['id'])
    legacy=(p/'irq-guard.json').is_file()
    guard=p/('irq-guard.json' if legacy else 'transport.json')
    manifest=p/('raw-manifest.json' if legacy else 'manifest.json')
    pins=json.loads(manifest.read_bytes())
    for f in (*files,guard):
        check(pins[f.name]==sha(f),row['id']+' '+f.name)
    trace=list(csv.DictReader(files[1].read_text().splitlines()))
    check(trace[0]['event']=='begin' and trace[-1]['event']=='end','client')
    zero=int(trace[0]['start_ns'])
    end=int(trace[-1]['end_ns'])-zero
    sinks=[int(t['end_ns'])-zero for t in trace if t['event']=='sink']
    check(len(sinks)==7 and int(trace[-1]['file_bytes'])==49*2**20,'size')
    stamps={}
    for kind in ('submit','recv'):
        keyed={int(r['seq']):int(r['end_ns'])-zero for r in trace if r['event']==kind}
        check(sorted(keyed)==list(range(1,8)),kind)
        stamps[kind+'_ns']=[keyed[i] for i in range(1,8)]
    check(all(0<x<=y<=end for x,y in zip(*stamps.values())), 'timestamps')
    ep=json.loads(files[0].read_bytes())['rows']
    check(len(ep)==row['n'],'number')
    tcp={}
    for role in ('nas','pc'):
        sides=[s[role]['tcp'] for s in ep]
        check(len({s['cookie'] for s in sides})==1,'flow')
        tcp[role]={key:sides[-1][key]-sides[0][key]
                   for key in ('segs_in','segs_out','data_segs_in','data_segs_out',
                               'total_retrans','bytes_retrans','total_rto')}
        check(all(value>=0 and value==row[role].get(k,value)
                  for k,value in tcp[role].items()),'tcp')
    raw=json.loads(guard.read_bytes())
    samples=raw if legacy else raw['events']['irq']['samples']
    def mark(s,tag):
        return s.get('host_'+tag+'_ns',round(s['host_'+tag+'_s']*10**9))-zero
    times=[(mark(s,'send'),mark(s,'reply'),s['irq']) for s in samples]
    left=max(i for i,(_,r,_) in enumerate(times) if r<0)
    right=min(i for i,(l,_,_) in enumerate(times) if l>end)
    cuts=[[l,r,n-times[left][2]] for l,r,n in times[left:right+1]]
    cs=[v['nas_uptime_cs']-samples[left]['nas_uptime_cs'] for v in samples[left:right+1]]
    check(all(u<v for u,v in zip(cs,cs[1:])), 'NAS uptime')
    check(all(l<=r and n>=0 for l,r,n in cuts) and all(a[0]<b[0] and a[2]<=b[2]
              for a,b in zip(cuts,cuts[1:])),'clock or irq')
    check(all(a['irq']<=b['irq'] and a['nas_uptime_cs']<b['nas_uptime_cs']
              for a,b in zip(samples,samples[1:])), 'guard order')
    wider=dict(delta=samples[-1]['irq']-samples[0]['irq'],samples=len(samples),
               uptime_cs=samples[-1]['nas_uptime_cs']-samples[0]['nas_uptime_cs'])
    return dict(whole_guard=wider,id=row['id'],endpoint_sha256=sha(files[0]),trace_sha256=sha(files[1]),
                guard_sha256=sha(guard),manifest_sha256=sha(manifest),tcp=tcp,client_end_ns=end,
                sink_ns=sinks,**stamps,irq_send_reply_ns_cumulative=cuts,irq_uptime_cs=cs)


def extract(root,proof):
    check(sha(proof)==PERF,'perf')
    items=json.loads(proof.read_bytes())['flows']
    return dict(schema='eth06-full-source-v1',fit_allowed=False,perf_sha256=PERF,
                windows=[take(p,r) for p,r in zip(sources(root),items,strict=True)])


if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('archives',type=Path)
    arg.add_argument('perf',type=Path)
    a=arg.parse_args()
    print(json.dumps(extract(a.archives,a.perf),indent=2,sort_keys=True))
