#!/usr/bin/env python3
"""Construct two indistinguishable size histograms, given aligned 64 KiB units.

Accounting witnesses only. The merge credits are not measured queue depths.
"""
import json
import sys
from pathlib import Path
from aggregation import replay, need


def pair(n, u):
    need(3*n<=u<=5*n and n>0, 'outside 3 to 5 units per request')
    # No fours. Most odd residuals can be absorbed by a single 2.
    two = (u-3*n)%2
    five = (u-3*n+two)//2
    no = [two, n-two-five, 0, five]
    rich = [0, max(4*n-u,0), n-abs(u-4*n), max(u-4*n,0)]
    for h in no, rich:
        need(min(h)>=0 and sum(h)==n and sum(k*v for k,v in enumerate(h,2))==u,
             'no feasible accounting witness')
    return no,rich


def member(rows):
    net = [0]
    pairs = []
    for r in rows:
        u,rem = divmod(r['sectors'],128)
        need(not rem,'partial unit')
        pairs.append(pair(r['reads'],u))
        net.append(net[-1]+r['merges']-(u-r['reads']))
    credit=[x-min(net) for x in net]
    for i,(r,histograms) in enumerate(zip(rows,pairs,strict=True)):
        for hist in histograms:
            formed=sum((k-1)*v for k,v in enumerate(hist,2))
            need(credit[i]+r['merges']==credit[i+1]+formed,'merge balance')
    return dict(boundary_credit=credit,no_four=[h[0] for h in pairs],
                many_four=[h[1] for h in pairs],quartets=sum(h[1][2] for h in pairs))


def witness(src):
    windows=replay(src)['windows']
    return dict(variant=src['variant'], sizes_KiB=[128,192,256,320],
                members=[member([w['members'][j] for w in windows]) for j in (0,1)])


if __name__ == '__main__':
    print(json.dumps(witness(json.loads(Path(sys.argv[1]).read_bytes())),indent=2,sort_keys=True))
