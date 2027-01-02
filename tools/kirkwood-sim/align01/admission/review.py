# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the archived triggers without fitting a timing model to the guest."""
from itertools import product
from pathlib import Path
import json
import sys
from .capture import EVIDENCE, ORDER, require
from ..engine import Engine
from ..challenge import scale
from ..search import design, run, ACTIONS


def sensitivity(ordered):
    # First issued wide extent, not the marker itself. If still below
    # threshold, extrapolate only the regular final run of +32 hits.
    def onset(dose):
        if dose['grants']:
            return dose['grants'][0]
        _,a,b=dose['steps'][-1]
        require(a[0]=='C' and a[-1]==0 and b[-1]==b[3]-a[3],'final run')
        return a[3]+4096

    starts={m:onset(ordered[m]['rows'][3]) for m in ORDER}
    require(starts==dict(ref=6688,W=6688,E=6688,pG=4192,pE=4192),'onset')
    engine=Engine()
    c=scale()
    keys=list(product((20,264),(1,2),(50,350),(6688,4192)))
    inputs=[design(c,2,d,2,0,16,200,first=(p+32)//16,size=n,setup=u)
            for n,d,u,p in keys]
    labels=['G512','W256','E384','N128']
    v=run(engine,[ACTIONS[k] for k in labels],inputs)
    table=[]
    for i,(n,d,u,p) in enumerate(keys):
        table.append(dict(mib=n,depth=d,setup_us=u,trigger=p,
                   rate_MiBs={k:round(float(v[0,j,i]),3) for j,k in enumerate(labels)},
                   jobs={k:int(v[5,j,i]) for j,k in enumerate(labels)}))
    return table


def review(data):
    ordered=data['ordered']
    matrix=[[len(ordered[m]['rows'][2+i]['grants']) for m in ORDER] for i in range(6)]
    require(matrix==[[8,16,9,8,9],[0,0,0,8,8],[0]*5,[0]*5,[1,2,9,1,9],[0,0,0,7,8]],'contrast')
    for m in ORDER:
        rows=ordered[m]['rows']
        require([len(r['grants']) for r in rows[:2]]==[0,matrix[1][ORDER.index(m)]],'transfer')
        require([r['rpc'] for r in rows[2:]]==[160]*6,'fixed demand')
        steps=rows[3]['steps']
        loss=[a for n,a,b in steps if a[3]>16 and a[0] not in 'CG']
        require([e[3] for e in loss]==[2560,2591,2528] and loss[0][-1]==2496,'inversion')
        require(next(a for n,a,b in steps if a[3]==2592)[-1]==(2496 if m.startswith('p') else 0),'credit')
    shared=data['shared']['rows']
    require([len(r['grants']) for r in shared]==[8,0]*3,'shared')
    for r in shared[1::2]:
        require(any(a[0]=='S' and a[3]==2592 and a[-1]==2528 for _,a,b in r['steps']),'missing marker')
    natural={}
    for m,boot in data['standard'].items():
        rows=boot['rows']
        require([r['threads'] for r in rows[-6:]]==[2,2,1,1,2,2],'threads')
        require(all(not set(r['branches']).intersection('MLU') for r in rows),'unexpected veto')
        natural[m]=[len(r['grants']) for r in rows[-6:]]
    return dict(natural=natural,columns=list(ORDER),controlled=matrix,sensitivity=sensitivity(ordered))


if __name__=='__main__':
    base=Path(sys.argv[1]) if len(sys.argv)>1 else EVIDENCE/'align-01b/v1'
    print(json.dumps(review(json.loads((base/'capture.json').read_text())),indent=2,sort_keys=True))
