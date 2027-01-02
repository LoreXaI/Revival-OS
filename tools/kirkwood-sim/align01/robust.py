# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen all grant geometries on new mixed stresses and compare like scopes."""
import json
import sys
import numpy as np
from .engine import Engine
from .search import design, run, GRANTS, BASE, env, rounded, names, pareto, envelope, METRICS
from .challenge import scale
from read04.first import require

def suite(e):
    c=scale()
    data={}
    # Compare upper bounds at identical effective pressure and service.
    conditions=env(4196282,4096)
    labels=names(GRANTS)
    masks=dict(all=np.ones(len(labels),bool),
               no_larger_window=np.array([w+t<=10 for w,t in GRANTS]),
               same_distance=np.array([t==2 for w,t in GRANTS]),
               preserve_volume=np.array([t+w<=10 and w==8 for w,t in GRANTS]))
    total=0
    for rpc,depth,workers in ((2,2,2),(4,2,2),(2,4,4),(4,4,4)):
        chunks=[]
        for i in range(0,len(conditions),512):
            ds=[design(c,rpc,depth,workers,**kw) for kw in conditions[i:i+512]]
            chunks.append(run(e,GRANTS,ds))
        v=np.concatenate(chunks,axis=2)
        total+=v.shape[1]*v.shape[2]
        bounds={}
        for name,mask in masks.items():
            idx=np.flatnonzero(mask)
            winner=[]
            for sample in (slice(None,2048),slice(2048,None),slice(None)):
                r=v[0,mask,sample]
                regret=np.max(r,axis=0)-r
                mean=np.mean(regret,axis=1)
                worst=np.max(regret,axis=1)
                winner.append(dict(mean=[(labels[idx[i]],round(mean[i].item(),5))
                                          for i in np.argsort(mean)[:3]],
                                   worst=[(labels[idx[i]],round(worst[i].item(),5))
                                          for i in np.argsort(worst)[:3]]))
            bounds[name]=winner
        metrics=envelope(v)
        delta=v[0]-v[0,BASE]
        data[f'{rpc*64}.{depth}.{workers}']=dict(choices=bounds,
            front=[labels[i] for i in pareto(metrics)],
            rows=rounded(np.column_stack((metrics,np.percentile(delta,[0,10,50,90,100],axis=1).T,
                                          np.max(v[1]-v[1,BASE],axis=1)))))
    return dict(count=total,labels=labels,columns=METRICS+['min','p10','p50','p90','max','p99_worst_delta_ms'],data=data)

def summary(grid,robust,offset):
    # Join separately evaluated dimensions without mixing implicit workload weights.
    f=grid['final']
    knobs=['G512.128.2.2','G512.128.2.4','G512.256.2.2','G512.128.4.2',
           'G512.128.4.4','G512.256.4.4','W256.128.2.2','E384.128.2.2','E384.256.2.2']
    rows={}
    for k in knobs:
        j=f['labels'].index(k)
        label={'G512':'B','W256':'W','E384':'384'}[k.split('.')[0]]
        v=[x[label] for x in offset['groups'].values()] if label!='B' else None
        rows[k]=dict(vector=f['rows'][j],on_front=[k in x['on_front'] for x in grid['refinement']],
                    additional_user_max_ms=max(s['delta_first_ms'][2] for s in v) if v else None)
    require(robust['count']==4096*4*len(GRANTS),'count')
    # The global frontier permits other clients. Recompute at fixed demand
    # from the published four-decimal vectors for the two NAS-only decisions.
    scoped={}
    for rpc in (128,256):
        for kernel in (False,True):
            subset={k:v for k,v in zip(f['labels'],f['rows'],strict=True)
                    if k.split('.')[1:3]==[str(rpc),'2'] and (kernel or k.startswith('G512.'))}
            scoped[f"{rpc}.{'kernel' if kernel else 'workers'}"]=[
                list(subset)[i] for i in pareto(list(subset.values()))]
    return dict(nas_fixed_demand=scoped,transfers=grid['transfers']+robust['count'],columns=f['columns'],rows=rows)

if __name__=='__main__':
    if len(sys.argv)==1:
        result=suite(Engine(6))
    else:
        from pathlib import Path
        result=summary(*(json.loads((Path(sys.argv[1])/(p+'.json')).read_text())
                         for p in ('grid','robust','offsets')))
    print(json.dumps(result,sort_keys=True,indent=1))
