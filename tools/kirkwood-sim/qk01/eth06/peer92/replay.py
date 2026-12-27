# SPDX-License-Identifier: GPL-3.0-or-later
"""Project metadata onto QK sequence intervals, never assume GSO represents wire frames."""
from bisect import bisect_right
from ..analysis import require
from ..sequence import _Direction, _options


def flow(packets, deliveries_ns=(), block=65536):
    """Client is side 0. Only use same-host CLOCK_MONOTONIC application timestamps."""
    require(packets and packets[0]['flags']&2 and packets[0]['kind']==2,'SYN')
    start=packets[0]['ns']
    require(all(t>=start for t in deliveries_ns) and list(deliveries_ns)==sorted(deliveries_ns),
            'application clock')
    pair=[_Direction(i) for i in range(2)]
    holes=[None,None]
    order=[]
    for p in packets:
        i=2-p['kind']
        own,peer=pair[i],pair[1-i]
        opts=bytes.fromhex(p['opts'])
        mss,sack=_options(opts,p['flags'])
        ns=p['ns']-start
        require(not order or ns>=order[-1][1],'monotonic')
        order.append((i,ns))
        own.record(ns,p['seq'],p['ack'],p['flags'],p['length'],mss,sack,peer,block)
        e=own.report['events'][-1]
        e.update(win_raw=p['win'],gso=p.get('gso'),
                 delivered_before=bisect_right(deliveries_ns,p['ns']) if deliveries_ns else None)
        if p['length']:
            holes_now=len(own.intervals)>1 or own.intervals[0][0]>0
            if holes_now and holes[i] is None:
                holes[i]=ns
            elif not holes_now and holes[i] is not None:
                e['all_gaps_closed_ns']=ns-holes[i]
                holes[i]=None
    require(all(v.report['origin']=='syn' for v in pair),'both SYNs')
    return [dict(v.report,open_gap=holes[i] is not None) for i,v in enumerate(pair)]


def join_ranges(side, ranges):
    """F2.5 / data linkage by relative stream intervals after ISN and tuple checks.

    No matching by absolute clock. Return all overlaps, including repeat ambiguity.
    Both lists need to share the same verified origin. Ranges may contain holes.
    """
    require(side['origin']=='syn','unknown stream origin')
    index=sorted((e['seq'],e['end'],i) for i,e in enumerate(side['events']) if e['payload_B'])
    high=[]
    for _,end,_ in index:
        high.append(max(high[-1] if high else 0,end))
    for a,b in ranges:
        require(0<=a<b,'interval')
        j=bisect_right(high,a)
        hits=[]
        while j<len(index) and index[j][0]<b:
            start,end,i=index[j]
            if end>a:
                hits.append((i,max(start,a),min(end,b)))
            j+=1
        yield hits
