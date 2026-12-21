#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compute observed minus frozen simulated values. No quality reclassification."""
import json,sys,hashlib
from collections import defaultdict
from pathlib import Path
from statistics import median

def require(test):
    if not test:
        raise ValueError('incompatible series')

def score(data,prior):
    require(data['schema']=='mem03-md-observed-v1' and data['source_kind']=='physical'
            and data['fit_allowed'] is False and data['profile']=='X0D')
    require(prior['source_kind']=='simulated' and prior['fit_allowed'] is False)
    keys=('xor_wall_ns','reader_bytes_H','p95_gap_H_ns','reader_B_common','p95_gap_xor_ns',
          'completed_1s','waves_both','both_pending_ns')
    groups=defaultdict(list)
    records=[]
    require(len(data['rows'])==len(prior['predictions'])==18)
    for x,p in zip(data['rows'],prior['predictions'],strict=True):
        require(all(x[k]==p[k] for k in ('id','size_B','arm','replica')))
        delta={}
        for k in keys:
            v=x[k]
            if v is None:
                require(k in ('p95_gap_H_ns','p95_gap_xor_ns'))
                delta[k]=None
            else:
                require(type(v) is int and v>=0)
                delta[k]=v-p[k]
        require(x['xor_wall_ns']>0 and x['reader_bytes_H']%131072==x['reader_B_common']%131072==0)
        groups[p['size_B'],p['arm']].append(delta)
        records.append(dict(id=x['id'],error=delta))
    def complete(series,fn):
        return fn(series) if None not in series else None
    stats=[]
    for (size,arm),errors in groups.items():
        stats.append(dict(size_B=size,arm=arm,n=len(errors),median_error={
            k:complete([e[k] for e in errors],median) for k in keys},
            mean_absolute_error={k:complete([e[k] for e in errors],lambda vs:sum(map(abs,vs))/len(vs)) for k in keys}))
    return dict(schema='mem03-md-residual-v1',fit_allowed=False,decision_eligible=False,
                sign='physical minus simulated',groups=stats,rows=records)

if __name__=='__main__':
    raw=Path(sys.argv[2]).read_bytes()
    require(hashlib.sha256(raw).hexdigest()=='41f7c4efcbeb82f7d11850f443e3edbc6f00370acfe3ef0fea635bb9b388e98e')
    print(json.dumps(score(json.loads(Path(sys.argv[1]).read_bytes()),json.loads(raw)),indent=2))
