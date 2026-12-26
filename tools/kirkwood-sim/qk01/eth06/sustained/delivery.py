# SPDX-License-Identifier: GPL-3.0-or-later
"""Relate seven application deliveries to the Linux client callback timeline."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from . import require, MIB
from .depth import reader
from ..observer.read_pairs import gaps, reduce_trace

GUEST = '8d9636690348d6b452fe3efc7b66faab3d46cb6b75fed3a401b5177dba7dab58'
OLD = 'c95fc1aaa3260f2afdede456de894add9471e85719f97bb38f4b4334e2f165ca'


def margin(g):
    return min(g[2],g[4])-max(g[1],g[3],g[5])


def decompose(row):
    """Partition each interval from previous sink to this sink.

    First account for time before the client submits this READ. Then
    time to its callback, then residual. Report overlaps separately.
    No attribution of on-wire arrival, remote CPU or service time.
    """
    sub, recv, sink = [row[k] for k in ('submit','recv','sink')]
    require(all(len(s)==7 for s in [sub,recv,sink]), 'geometry')
    require(min(gaps(sub)+gaps(sorted(recv))+gaps(sink))>0, 'clock')
    parts=[]
    previous_pending=[]
    last=ready=0
    for sent,done,delivered in zip(sub,recv,sink):
        previous_pending.append(max(0,ready-done))
        ready=max(ready,done)
        require(sent < done and ready <= delivered, 'impossible delivery')
        start=max(last,sent)
        seen=max(start,done)
        part=[start-last,seen-start,delivered-seen]
        require(sum(part)==delivered-last and min(part)>=0,'gap')
        parts.append(part)
        last=delivered
    return dict(id=row['id'], parts_ns=parts, predecessor_pending_ns=previous_pending,
                early_ns=[max(prev-done,0) for prev,done in zip([0]+sink,recv)],
                reordered=sum(t<max(recv[:i+1]) for i,t in enumerate(recv)),
                callback_margin_ns=margin(gaps(sorted(recv))),
                sink_margin_ns=margin(gaps(sink)))


def pair(rows):
    require(len(rows)==2 and len({r['trace_sha256'] for r in rows})==2
            and len({r['id'] for r in rows})==2, 'distinct runs')
    require([r['window_B'] for r in rows]==[0,8*MIB], 'client order')
    metric=[reader(r) for r in rows]
    require([m['max_depth'] for m in metric]==[2,1], 'actual depth')
    return dict(metrics=metric, decomposition=list(map(decompose,rows)),
                sign_matches=[m['margin_ns']>0 for m in metric]==[True,False],
                fit_allowed=False, paired_replicates=1)


def replay(evidence):
    def load(path,pin):
        raw=(evidence/path).read_bytes()
        require(sha256(raw).hexdigest()==pin,'source')
        return json.loads(raw)
    old=load('read-pairs-v1/input.json',OLD)
    reduce_trace(old)
    guest=load('depth-v1/guest.json',GUEST)
    sets={'historical':old['rows'],'guest_qd1':[],'guest_qd2':[]}
    for r in guest['w1']+guest['w2']:
        sets['guest_qd'+str(reader(r)['max_depth'])].append(r)
    result={}
    for name,rows in sets.items():
        data=[decompose(r) for r in rows]
        result[name]=dict(n=len(rows),rows=data,
            with_reordering=sum(r['reordered']>0 for r in data),
            callback_alternation=sum(r['callback_margin_ns']>0 for r in data),
            sink_alternation=sum(r['sink_margin_ns']>0 for r in data),
            alternation_without_reordering=sum(
                r['sink_margin_ns']>0 and not r['reordered'] for r in data))
    return dict(groups=result,fit_allowed=False,
                columns=['before_submit','own_callback','remaining_to_sink'])


if __name__=='__main__':
    print(json.dumps(replay(Path(sys.argv[1])),sort_keys=True,indent=2))
