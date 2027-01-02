# SPDX-License-Identifier: GPL-3.0-or-later
"""Challenge the 500 ms interactive read and 12 ms skew without selecting a lucky offset."""
from multiprocessing import Pool
from itertools import product
from statistics import median
import json
from .paired import plan
from .mixed import trial

def pair(p):
    ports,q,pattern,delay=p
    size=(264,1) if pattern=='short' else (264,264)
    rows=[trial(m,ports,q,calendar=plan,sizes=size,delay_us=delay)
          for m in ['B','W','256','384','512']]
    base=rows[0]
    return [[round(100*(r['both']/base['both']-1),4),
             round(r['first_ms'][1]-base['first_ms'][1],4),sum(r['jumps']),sum(base['jumps'])]
            for r in rows[1:]]

def suite(threads=4):
    shifts=dict(short=range(470000,530001,1000),skew=range(10000,14001,100))
    groups={}
    with Pool(threads) as pool:
        for p,q,pat in product([1,2],[0,128,320],shifts):
            days=list(shifts[pat])
            v=pool.map(pair,[(p,q,pat,d) for d in days])
            rows={}
            for i,k in enumerate(['W','256','384','512']):
                values=[s[i] for s in v]
                a,b,_,_=zip(*values)
                rows[k]=dict(delta_rate_pct=[min(a),median(a),max(a)],
                             delta_first_ms=[min(b),median(b),max(b)],
                             worst_rate_us=days[a.index(min(a))],
                             worst_first_us=days[b.index(max(b))],
                             losses=sum(x<-.1 for x in a),slower=sum(x>1 for x in b),
                             points=values)
            groups[f'{p}-{q}-{pat}']=rows
    return dict(order='delta_pct delta_first_ms jumps reference_jumps',
                shifts_us={k:list(x) for k,x in shifts.items()},groups=groups)

if __name__=='__main__':
    print(json.dumps(suite(),sort_keys=True,separators=(',',':')))
