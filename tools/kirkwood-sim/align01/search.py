# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic blocked full factorial, paired transfer sweeps and withheld stresses."""
from itertools import product
from hashlib import sha256
import json
import sys
import numpy as np
from .engine import Engine, IX, OX, case, tick, validate
from read04.first import require

GRANTS=[(w,t) for w in range(2,17) for t in range(1,w+1)]
BASE=GRANTS.index((8,2))
METRICS='median_MiBs p10_MiBs p99_ms worst_gap_ms global_ms_MiB exposure_KiB ios tail_KiB'.split()
ACTIONS={'G512':(8,2),'W256':(4,2),'E384':(8,6),'N128':(2,2),'W384':(6,2),'E256':(8,4),'W1024':(16,2)}
def rounded(a):
    return np.round(a,4).tolist()

def names(vals):
    return [f'{w*64}/{t*64}' for w,t in vals]

def pareto(values):
    # Maximize the two rates. Minimize all other costs, keep identical points.
    v=np.round(np.array(values,dtype=float),5)
    v[:,:2]*=-1
    return [i for i,x in enumerate(v) if not ((v<=x).all(axis=1)&(v<x).any(axis=1)).any()]

def envelope(vals):
    return np.stack((np.median(vals[0],axis=1),np.percentile(vals[0],10,axis=1),
                     np.percentile(vals[1],90,axis=1),np.max(vals[2],axis=1),
                     np.median(vals[3],axis=1),np.max(vals[4],axis=1),
                     np.median(vals[5],axis=1),np.max(vals[6],axis=1)),axis=1)

def design(c,rpc,depth,workers,phase,credit,ack,*,speed=None,setup=50,extra=.6,
           us=50,duty=1,think=0,pressure=9999,serial=False,bus=1024,passes=2,
           outage=-1,penalty=0,first=262,size=264,profile='nfs'):
    # NFS envelopes inferred at N128 and N256 only. Other sizes are controls.
    scale={1:2,2:2,4:4,8:4,16:4}[rpc]
    src={'nfs':f'bdi-{4 if scale==2 else 3}-{scale*64}',
         'http':'http/http-get','aes':'http/https-get','chacha':'http-followup/https-chacha'}[profile]
    hot=c['calibration'][src]
    cost=hot['global_cpu_ms_MiB']+extra
    speed=c['scale'] if speed is None else speed
    # In envelope mode never charge CPU serially as well. In staged mode
    # use a separate physical link ceiling, excluding a second service cap.
    cap=min((112 if serial else hot['rest_MiB_s']),bus/passes)
    x=case(rpc=rpc,depth=depth,workers=workers,first=first+phase,credit=credit,
           ack=round(ack*1000),think=round(think*1000),wire=tick(cap),
           media=tick(speed),setup=round(setup*1000),pressure=pressure,
           outage=outage,penalty=penalty*1000000,size=size*16)
    return x,(cost,us,duty,serial)

def run(e,plans,designs):
    # Transform measured global CPU scales into one bottleneck or a stage.
    x=np.array([p[0] for p in designs],dtype=np.int64)
    cost,us,duty,serial=np.asarray([p[1] for p in designs]).T
    n=len(designs)
    z=np.tile(x,(len(plans),1))
    w,t=np.repeat(plans,n,axis=0).T
    z[:,IX['width']]=w
    z[:,IX['tail']]=t
    # Per-MiB CPU uses the geometry-specific operation count. The disk
    # service setup is elapsed time at a different resource, not CPU.
    size=x[:,IX['size']]//16
    y=e(z).reshape(-1,n,len(OX))
    cpu=cost+y[:,:,OX['ios']]*us/(size*1000)
    need=np.ceil(62500*cpu/duty).astype(np.int64)
    shape=(len(plans),n)
    wire=z[:,IX['wire']].reshape(shape)
    wire[:]=np.where(serial,wire,np.maximum(wire,need))
    z[:,IX['prep']]=np.where(serial,need,0).ravel()
    out=e(z).reshape(-1,n,len(OX))
    require(np.array_equal(out[:,:,4:6],y[:,:,4:6]),'service changed the demand schedule')
    return np.stack([size*1e9/out[:,:,0],out[:,:,2]/1e6,out[:,:,3]/1e6,cpu,
                     out[:,:,6],out[:,:,4],out[:,:,5]])

def broad(e,c):
    axes=[[1,2,4,8],[1,2,3,4,6,8],[1,2,3,4],[-2,-1,0,1],[1,2,3,4,5,6,8,16],[200,1000,2000]]
    stats=[]
    digest=sha256()
    for rpc in axes[0]:
        conditions=[design(c,rpc,*args) for args in product(*axes[1:])]
        vals=run(e,GRANTS,conditions)
        digest.update(np.round(vals,5).astype('<f8').tobytes())
        frontier=envelope(vals)
        front=pareto(frontier)
        base=vals[0,BASE]
        delta=100*(vals[0]/base-1)
        regret=np.max(vals[0],axis=0)-vals[0]
        # Record all points, including dominated ones.
        stats.append(dict(rpc_KiB=64*rpc,samples=len(conditions),pareto=names([GRANTS[i] for i in front]),
                          rows=rounded(np.column_stack((frontier,np.min(delta,axis=1),
                                  np.median(delta,axis=1),np.max(delta,axis=1),
                                  np.mean(regret,axis=1),np.max(regret,axis=1))))))
    return dict(axes=axes,labels='rpc_cells depth workers phase_cells ack_budget_cells ACK_us',
                cells_KiB=64,columns=METRICS+['min_pct','median_pct','max_pct','mean_regret_MiBs','max_regret_MiBs'],
                grants=names(GRANTS),results=stats,digest=digest.hexdigest(),
                count=sum(x['samples'] for x in stats)*len(GRANTS))

def env(seed,n):
    # Interpolate distinct stress settings on a reproducible held-out stream.
    rng=np.random.default_rng(seed)
    choose=lambda a:rng.choice(a).item()
    return [dict(speed=choose([40,75,90,98,105,112]),setup=choose([20,75,175,400]),
                 extra=choose([.25,.8,1.3,2.5]),us=choose([0,40,120,300]),
                 duty=choose([.65,.85,1]),think=choose([0,80,350]),serial=choose([False,True]),
                 bus=choose([192,320,480,800]),passes=choose([2,3,4]),
                 pressure=choose([1536,9999,9999,9999]),outage=choose([0,440,1536,2512]),
                 penalty=choose([0,0,20,400]),phase=choose([-2,-1,0,1]),
                 ack=choose([125,400,850,1700,3200]),credit=choose([2,4,6,8,12,16]))
            for _ in range(n)]

def score(e,c,worlds,actual=False):
    # Each label gets the very same environment. Avoid pooling deployment scopes.
    configs=[]
    for rpc,depth,workers in product([2,4],[1,2,3,4],[1,2,3,4]):
        for key in ACTIONS:
            configs.append((key,rpc,depth,workers))
    result=[]
    for rpc,depth,workers in product([2,4],[1,2,3,4],[1,2,3,4]):
        ds=[design(c,rpc,depth,workers,**d) for d in worlds]
        result.append(run(e,list(ACTIONS.values()),ds))
    v=np.concatenate(result,axis=1)
    labels=[f'{k}.{r*64}.{d}.{w}' for k,r,d,w in configs]
    idx=labels.index('G512.128.2.2')
    costs=np.array([int(k!='G512')+int(k in ('E384','E256'))+int(w!=2)+int(r!=2)+int(d!=2)
                    for k,r,d,w in configs])
    vector=np.column_stack((envelope(v),costs))
    out=dict(count=len(configs)*len(worlds),worlds=len(worlds),labels=labels,
             columns=METRICS+['changed_controls'],rows=rounded(vector),
             pareto=[labels[i] for i in pareto(vector)])
    comps={}
    for k,j in enumerate(labels):
        typ,r,d,w=configs[k]
        own=labels.index(f'G512.{r*64}.{d}.2')
        if d==2 or j.startswith('G512.'):
            delta=v[0,k]-v[0,own]
            comps[j]=rounded([np.min(delta),np.percentile(delta,10),np.median(delta),np.max(delta),
                              np.mean(delta<-.01),np.mean(delta>.01),np.max(v[1,k]-v[1,own]),
                              np.max(v[3,k]-v[3,own]),np.max(v[4,k]-v[4,own])])
    out.update(local_delta=comps)
    if actual:
        out['knobs']={}
        current=['G512.128.2.2','G512.256.2.2','G512.128.3.2','G512.128.4.2','G512.256.4.2',
                 'W256.128.2.2','W256.256.2.2','E384.128.2.2','E384.256.2.2','E256.128.2.2']
        for j in current:
            k=labels.index(j)
            delta=v[0,k]-v[0,idx]
            out['knobs'][j]=rounded([np.min(delta),np.percentile(delta,10),np.median(delta),
                                    np.percentile(delta,90),np.max(delta),np.mean(delta<-.01),np.mean(delta>.01)])
        out['factorials']={}
        for name in ('W256','E256','E384'):
            for r in (2,4):
                def pick(k,z):return v[0,labels.index(f'{k}.{z*64}.2.2')]
                out['factorials'][name+str(r*64)]=rounded(np.percentile(
                    pick(name,r)-pick('G512',r)-pick(name,2)+pick('G512',2),[0,10,50,90,100]))
    return out

def stability(e,c):
    tests=[]
    for seed,n in ((191,512),(8041,2048),(2603869,4096)):
        worlds=env(seed,n)
        result=score(e,c,worlds,True)
        tests.append(dict(seed=seed,worlds=n,knobs=result['knobs'],factorials=result['factorials'],
                          on_front=result['pareto'],count=result['count']))
    return tests,result

def main(threads):
    e=Engine(threads)
    c=validate(e)
    screen=broad(e,c)
    refinement,final=stability(e,c)
    return dict(broad=screen,refinement=refinement,final=final,
                transfers=screen['count']+sum(t['count'] for t in refinement))

if __name__=='__main__':
    print(json.dumps(main(int(sys.argv[1]) if len(sys.argv)>1 else 4),indent=1,sort_keys=True))
