# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed transfer geometry, measured service clocks, outage, client and cache stress."""
from itertools import product
import json
import numpy as np
from pipeline01.replay import source,REF,DIR,INPUTS,archived,compare
from .engine import Engine,case,IX,tick
from .search import design,run,ACTIONS,rounded
from read04.first import require

VARIANTS=dict(ACTIONS,E512=(8,8),**{'full1024':(16,16)})
SERVICES={'n128':(2,2,'bdi-4-128'),'n256':(4,2,'bdi-3-256'),'http':(1,8,'http/http-get'),
          'aes':(1,8,'http/https-get'),'chacha':(1,8,'http-followup/https-chacha')}

def scale():
    a=archived()
    return dict(calibration=a['rows'],scale=compare(a)['rate'])

def clocks():
    data={}
    for where in ('local','multi'):
        for r in json.loads(source(REF,DIR+'grow512-191/'+INPUTS[where])):
            if where=='local' and r['test']=='long-b':
                t=np.array(r['step_ns'][1:],np.int64)
                # First interval excluded. Cycle to extend beyond the end.
                total=np.cumsum(np.resize(t,266),dtype=np.int64)
                clock=np.interp(np.arange(264*16+32),np.arange(267)*16,np.r_[0,total]).astype(np.int64)
            if r['test'] in [s[2] for s in SERVICES.values()]:
                data[r['test']]=np.diff(r['delivery_ns'])//16
    require(all(len(t)==263 and min(t)>0 for t in data.values()),'delivery clocks')
    return {s:np.r_[clock,v] for s,v in data.items()}

def interval(v):
    return rounded(np.percentile(v,[0,50,100]))

def timed(e):
    data=clocks()
    table={}
    for service,(r,d,name) in SERVICES.items():
        labels=list(product(VARIANTS,(-2,-1,0,1)))
        ds=np.repeat([case(rpc=r,depth=d,first=262+p,width=VARIANTS[k][0],tail=VARIANTS[k][1])
                      for k,p in labels],263,axis=0)
        out=e(ds,data[name]).reshape(len(labels),263,-1)
        table[service]={}
        for (k,p),y in zip(labels,out,strict=True):
            table[service][f'{k}.{p}']=dict(rate=interval(263e9/(y[:,0]-y[:,1])),
                        p99=interval(y[:,2]/1e6),maximum=interval(y[:,3]/1e6),ops=int(y[0,4]))
    rows=archived()['rows']
    checks={}
    for k,row in rows.items():
        if row['group'] in ('prior','single'):
            s='n128' if row['KiB_rpc']<192 else 'n256'
        elif k in ('http-followup/http-cold','http-followup/https-aes-cold'):
            s='aes' if 'aes' in k else 'http'
        else:
            continue
        def compare_band(m,val):
            a=[v[m] for name,v in table[s].items() if name.startswith('G512.')]
            return [min(min(q) for q in a),val,max(max(q) for q in a)]
        checks[k]=dict(rate=compare_band('rate',row['rest_MiB_s']),p99=compare_band('p99',row['p99_ms']))
    return dict(count=len(labels)*263*len(table),rows=table,checks=checks)

def controls(e,c):
    out={}
    for service,(r,d,name) in SERVICES.items():
        profile=service if not service.startswith('n') else 'nfs'
        ref=c['calibration'][name]
        slots=[(phase,at,penalty,depth,workers) for phase in range(-2,2)
               for at,penalty in [(-1,0),(0,400),(27*16,400),(95*16,400),(178*16,400)]
               for depth in sorted({d,1,3,4,8}) for workers in (1,2,4)]
        cfg=[design(c,r,depth,workers,phase,16,200,profile=profile,outage=at,penalty=penalty)
             for phase,at,penalty,depth,workers in slots]
        v=run(e,list(VARIANTS.values()),cfg)
        groups={}
        for i,k in enumerate(VARIANTS):
            deltas=[]
            first=[]
            native=[]
            for j,(phase,at,penalty,depth,workers) in enumerate(slots):
                if depth!=d or workers!=2:continue
                if at==-1:
                    native.append(v[:,i,j])
                else:
                    refj=slots.index((phase,-1,0,depth,workers))
                    dt=264000/v[0,i,j]-264000/v[0,i,refj]
                    (first if at==0 else deltas).append(dt)
            a=np.array(native)
            groups[k]=dict(phase_rates=rounded(a[:,0]),p99=interval(a[:,1]),cpu=interval(a[:,3]),
                           span=interval(a[:,4]),storage=interval(a[:,5]),unused=interval(a[:,6]),
                           delay_mid=interval(deltas),delay_initial=interval(first))
        out[service]=dict(count=len(slots)*len(VARIANTS),base=ref['MiB_s'],summary=groups,
                          workers={str(w):interval([v[0,0,i] for i,x in enumerate(slots)
                                   if x[4]==w and x[3]==d and x[2]==0]) for w in (1,2,4)})
    return out

def stops(e):
    rows={}
    for k,(w,t) in VARIANTS.items():
        rows[k]={}
        for threshold in (8,16,32):
            a=e([case(width=w,tail=t,first=threshold*16+6+p,size=size*16)
                 for p in (-2,-1,0,1) for size in range(16,65)]).reshape(4,-1,9)
            rows[k][threshold]=dict(stop16=a[:,0,5].tolist(),tail_KiB=interval(a[:,:,5]),
                                    live_max=int(a[:,:,6].max()),ios64=a[:,-1,4].tolist())
    return rows

def sensitivity(e,c):
    # NFS with the same OR different demand. Compare computational placement,
    # backpressure, command cost and change of phase within the same pair.
    cases={}
    for service in ('n128','n256','http','aes','chacha'):
        r,d,_=SERVICES[service]
        profile='nfs' if service.startswith('n') else service
        tests=list(product((-2,-1,0,1),(50,200,600),(0,80,300),(1,.75),(False,True),(2,8,16),(200,2000)))
        v=run(e,list(VARIANTS.values()),[design(c,r,d,2,p,q,ack,setup=s,us=u,duty=duty,serial=stage,profile=profile)
                for p,s,u,duty,stage,q,ack in tests])
        rows={}
        for i,k in enumerate(VARIANTS):
            delta=v[0,i]-v[0,0]
            lo=int(np.argmin(delta))
            cols={'delta':interval(delta),'worst':tests[lo],'p99_penalty':interval(v[1,i]-v[1,0])}
            for stage in (False,True):
                cols[str(stage)]=interval([a for a,t in zip(delta,tests) if t[4]==stage])
            rows[k]=cols
        cases[service]=dict(count=v.shape[1]*v.shape[2],results=rows)
    return cases

def full(e):
    c=scale()
    return dict(clock=timed(e),controls=controls(e,c),stops=stops(e),stress=sensitivity(e,c))

if __name__=='__main__':
    print(json.dumps(full(Engine(4)),sort_keys=True,indent=1))
