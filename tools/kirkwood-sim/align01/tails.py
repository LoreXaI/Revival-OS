# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrospective residuals and order only. The original calendars stay frozen."""
from itertools import product
from pathlib import Path
from statistics import median, mean
import json
import sys
from pipeline01.replay import archived, INPUTS, REF, DIR, source
from read04.first import require

def p99(intervals):
    return sorted(intervals)[(99*len(intervals)+99)//100-1]

def residual(lo,x,hi):
    # Signed model minus observation. Even the nearest edge is an optimistic bound.
    require(0<lo<=hi and x>0,'band')
    a,b=lo-x,hi-x
    d=max(a,min(0,b))
    return dict(signed_ms=[a,b],signed_pct=[100*a/x,100*b/x],
                nearest_ms=d,abs_min_ms=abs(d),abs_min_pct=abs(100*d/x),
                direction='over' if a>0 else 'under' if b<0 else 'inside')

def roll(rows):
    v=[r['error'] for r in rows]
    return dict(n=len(v),under=sum(e['direction']=='under' for e in v),
                over=sum(e['direction']=='over' for e in v),
                inside=sum(e['direction']=='inside' for e in v),
                median_ms=median(e['abs_min_ms'] for e in v),
                mean_ms=mean(e['abs_min_ms'] for e in v),
                median_pct=median(e['abs_min_pct'] for e in v),
                mean_pct=mean(e['abs_min_pct'] for e in v),
                median_signed_ms=median(e['nearest_ms'] for e in v))

def contrast(a,b,x,y):
    # Do not pick a phase per observation or break ties with the measured latency.
    lo,hi=b[0]-a[1],b[1]-a[0]
    if a==b:
        verdict='same_input'
    elif lo<=0<=hi:
        verdict='unresolved'
    elif y==x:
        verdict='physical_tie'
    else:
        verdict='match' if (lo>0)==(y>x) else 'opposite'
    return dict(delta=[lo,hi],observed=y-x,verdict=verdict)

def evaluate(folder):
    old=json.loads((folder/'validation.json').read_bytes())['external']
    clocks=json.loads((folder/'challenge.json').read_bytes())['clock']['checks']
    measured=archived()['rows']
    rows={}
    for group,file in INPUTS.items():
        data=json.loads(source(REF,DIR+'grow512-191/'+file))
        for r in data:
            k=r['test']
            if k not in old:continue
            base=old[k]
            if group=='local':
                ns=r['step_ns'][1:]
            else:
                ns=[b-a for a,b in zip(r['delivery_ns'],r['delivery_ns'][1:])]
            require(len(ns)==263 and min(ns)>0 and round(p99(ns)/1e6,5)==base['observed_p99'],k)
            v=measured[k]
            x=p99(ns)/1e6
            band=base['modeled_p99']
            ranked=sorted(enumerate(ns,2),key=lambda p:-p[1])
            ordinary=[n for n in ns if n<=350000000]
            alt=clocks[k]['p99'] if k in clocks else None
            if alt:require(abs(alt[1]-x)<.000006,'clock')
            nfs='read' in r
            tag=('prior-'+r['mode'] if group=='prior' else
                 'rpc128' if nfs and v['KiB_rpc']<192 else 'rpc256' if nfs else
                 'local' if group=='local' else 'aes' if 'aes' in k else 'http')
            rows[k]=dict(group=tag,observed_ms=x,predicted_ms=band,error=residual(band[0],x,band[1]),
                         clock_error=residual(alt[0],x,alt[2]) if alt else None,
                         counts=v['member_reads'],MiB=sum(v['member_sectors'])/2048,
                         request_KiB=r.get('request_KiB'),rpc_KiB=v.get('KiB_rpc'),
                         maximums_MiB_ms=[[i,d/1e6] for i,d in ranked[:5]],
                         isolated_over350=len(ns)-len(ordinary),without_over350=p99(ordinary)/1e6,
                         after16=p99(ns[15:])/1e6,linear_p99=(.62*ranked[3][1]+.38*ranked[2][1])/1e6,
                         p50_ms=median(ns)/1e6,mean_ms=mean(ns)/1e6,
                         predicted_mean_ms=[1000/rate for rate in reversed(base['modeled_rest'])])
            # Conservative even if fastest mean and largest p99 have different phases.
            rows[k].update(observed_over_mean=x/rows[k]['mean_ms'],
                           predicted_over_mean_ceiling=band[1]/rows[k]['predicted_mean_ms'][0])
    require(len(rows)==15,'holdout')
    groups={'all':list(rows.values())}
    for v in rows.values():
        groups.setdefault(v['group'],[]).append(v)
        if v['rpc_KiB']:
            groups.setdefault('nfs',[]).append(v)
            groups.setdefault('both' if all(v['counts']) else 'one',[]).append(v)
            groups.setdefault('slow' if v['isolated_over350'] else 'other',[]).append(v)
    comparisons={}
    for a,b in product(('01-ref','05-ref','07-ref'),('02-l256','03-l1024','04-seq128','06-seq128')):
        r,s=rows[a],rows[b]
        c={}
        for key in ('observed_ms','after16','without_over350'):
            # Alternative windows are descriptive physical deltas only.
            c[key]=s[key]-r[key]
        for metric,obs in [('p99','observed_p99'),('total','observed_MiB_s'),('rest','observed_rest')]:
            c[metric]=contrast(old[a]['modeled_'+metric],old[b]['modeled_'+metric],old[a][obs],old[b][obs])
        c['clock']=contrast(clocks[a]['p99'][::2],clocks[b]['p99'][::2],r['observed_ms'],s['observed_ms'])
        comparisons[a+'>'+b]=c
    ordered=['05-ref>02-l256','05-ref>03-l1024','05-ref>04-seq128','07-ref>06-seq128']
    checks={}
    for name,pairs in [('all12',list(comparisons)),('documented',ordered),('sequential',ordered[-2:])]:
        checks[name]={m:[comparisons[p][m]['verdict'] for p in pairs] for m in ['p99','total','rest','clock']}
    return dict(rows=rows,groups={k:roll(v) for k,v in groups.items()},
                shifted=roll([dict(error=r['clock_error']) for r in rows.values() if r['clock_error']]),
                comparisons=comparisons,documented=ordered,checks=checks,
                cache={k:[v['p99_ms'],sum(v['member_sectors'])/2048] for k,v in measured.items()
                       if k.startswith('bdi-') or k in ('http/http-get','http/https-get','long-b')})

if __name__=='__main__':
    print(json.dumps(evaluate(Path(sys.argv[1])),indent=1,sort_keys=True))
