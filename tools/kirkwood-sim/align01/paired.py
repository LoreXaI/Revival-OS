# SPDX-License-Identifier: GPL-3.0-or-later
"""Second-user checks on earlier renewal, and cuts every 64 KiB."""
from itertools import product
import json
from .mixed import START, SCENARIOS, trial, frontier, schedule, COLUMNS
from read04.first import require

def plan(extra,region,phase,boundary,stop,pressure_at,*,mode):
    if mode in ('B','W'):
        yield from schedule(extra,region,phase,boundary,stop,pressure_at,mode=mode)
        return
    require(not (extra or phase or boundary),'baseline')
    off=0
    tail=128
    while True:
        marker=off if off<256 else 192 if off==256 else off-tail
        if marker>=stop:
            break
        wide=off>=START and (pressure_at is None or marker<pressure_at)
        size=512 if wide else 128
        yield marker,off,size
        off+=size
        tail=int(mode) if wide else 128

def cuts(k):
    seq=list(plan(0,4096,0,False,65*1024,None,mode=k))
    tails={}
    for end in range(16384,65537,64):
        tails[end]=sum(n for a,o,n in seq if a<end)-end
    ref={p:tails[p] for p in (16384,16576,17408,32768)}
    return dict(cuts=ref,mean_KiB=round(sum(tails.values())/len(tails),4),max_KiB=max(tails.values()))

def suite():
    variants=['B','W','256','384','512']
    rows={}
    diff={k:[] for k in variants}
    for ports,q,name in product((1,2),(0,128,320),SCENARIOS):
        p=f'{ports}-{q}-{name}'
        data={k:trial(k,ports,q,calendar=plan,**SCENARIOS[name]) for k in variants}
        for k,r in data.items():
            b=data['B']
            diff[k].append((p,100*(r['both']/b['both']-1),r['first_ms'][1]-b['first_ms'][1]))
        rows[p]=dict(pareto=frontier(data),rows={k:list(r.values()) for k,r in data.items()})
    return dict(rows=rows,columns=COLUMNS,stops={k:cuts(k) for k in variants},
                delta={k:dict(min_pct=min(v,key=lambda x:x[1]),max_pct=max(v,key=lambda x:x[1]),
                        worst_first_ms=max(v,key=lambda x:x[2]),losses=sum(x[1]<-.1 for x in v))
                       for k,v in diff.items()})

if __name__=='__main__':
    print(json.dumps(suite(),sort_keys=True,separators=(',',':')))
