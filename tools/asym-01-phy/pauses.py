"""Analyse completed 64 KiB blocks on one clock. No live probes."""
from collections import Counter
from itertools import accumulate
from math import gcd, hypot, cos, sin, tau

UNIT=65536
MS=1000000
LIMITS=(1,2,4,8,16,32)

def check(test):
    if not test:
        raise ValueError('invalid block trace')

def phase(stamps,period):
    if not stamps:
        return None
    angles=[tau*(t%period)/period for t in stamps]
    return round(hypot(sum(map(cos,angles)),sum(map(sin,angles)))/len(angles),5)

def analyse(gaps,first,mss=None,burst=False):
    check(len(gaps)==4095 and type(first) is int and first>=0)
    check(all(type(t) is int and t>=0 for t in gaps))
    check(mss is None or type(mss) is int and mss>0)
    end=list(accumulate(gaps,initial=first))
    # i counts completed blocks at end of interval. Separate paced boundaries.
    sets={'all':list(range(2,4097))}
    if burst:
        sets.update(inside=[i for i in sets['all'] if i%8!=1],boundary=list(range(9,4097,8)))
    result={}
    for name,ids in sets.items():
        cuts={}
        for limit in LIMITS:
            hits=[i for i in ids if gaps[i-2]>limit*MS]
            duration=sum(gaps[i-2] for i in hits)
            cuts[str(limit)]=dict(count=len(hits),sum_ns=duration,excess_ns=duration-len(hits)*limit*MS)
        hits=[i for i in ids if gaps[i-2]>2*MS]
        blocks=[j-i for i,j in zip(hits,hits[1:])]
        stamps=[end[i-1] for i in hits]
        spacing=[v-u for u,v in zip(stamps,stamps[1:])]
        bins=Counter((i-1)//256 for i in hits)
        start=[end[i-2] for i in hits]
        start_distances=[v-u for u,v in zip(start,start[1:])]
        result[name]=dict(observations=len(ids),thresholds=cuts,
            pre_poll_count=sum(i%16==1 for i in hits),
            within_6570_7570_us=sum(6570000<=s%(10*MS)<7570000 for s in start),
            per_16MiB=[bins[i] for i in range(16)],
            intervals=[[i,end[i-2],end[i-1]] for i in hits],
            spacing_blocks=sorted(Counter(blocks).items()),
            exact_mss_steps=None if not mss else sum(b*UNIT%mss==0 for b in blocks),
            other_R10=phase([end[i-2] for i in ids if gaps[i-2]<=2*MS],10*MS),
            start_near_tick=sum(abs((s+5*MS)%(10*MS)-5*MS)<=MS//2 and s>=5*MS for s in start_distances),
            start_near_ms={str(p):sum(abs(s-p*MS)<=MS//2 for s in start_distances) for p in (10,20,30,40)},
            end_near_ms={str(p):sum(abs(s-p*MS)<=MS//2 for s in spacing) for p in (10,20,30,40)},
            phases={str(p):[phase([end[i-2] for i in hits],p*MS),phase(stamps,p*MS)]
                    for p in (5,9,10,11,20)})
    return dict(block_bytes=UNIT,mss=mss,blocks_per_alignment=None if not mss else mss//gcd(mss,UNIT),
                first_ns=first,total_ns=end[-1],groups=result)

def contrast(a,b):
    diff=b['total_ns']-a['total_ns']
    diff_tail={}
    for k in map(str,LIMITS):
        x,y=[d['groups']['all']['thresholds'][k] for d in (a,b)]
        d=y['excess_ns']-x['excess_ns']
        diff_tail[k]=dict(excess_delta_ns=d,capped_delta_ns=diff-d,
                          share_pct=round(100*d/diff,3) if diff else None)
    return dict(elapsed_delta_ns=diff,thresholds=diff_tail)

def tx_trace(tx):
    ts=tx['blocks_done_ns']
    check(len(ts)==4096 and tx['block_bytes']==UNIT and tx['bytes_enqueued']==2**28)
    from transport import fields
    mss=[fields(tx.get('tcp_info_'+s)).get('snd_mss') for s in ('before','after','after_receiver')]
    return dict(first=ts[0]-tx['begin_ns'],gaps=[b-a for a,b in zip(ts,ts[1:])],
                mss=mss[0] if mss[0] and len(set(mss))==1 else None)

def rx_trace(rx):
    check(rx['mib']==256)
    return dict(first=rx['elapsed_ns']-sum(rx['gaps_ns']),gaps=rx['gaps_ns'])

def reduce_traces(traces):
    check([r['mode'] for r in traces]=='full copy trunc splice splice trunc copy full'.split())
    summary=[]
    for r in traces:
        info=dict(mode=r['mode'])
        for endpoint in ('rx','tx'):
            info[endpoint]=analyse(**r[endpoint],mss=r['mss'])
        summary.append(info)
    diffs={k:contrast(summary[1][k],summary[6][k]) for k in ('rx','tx')}
    return dict(copy=diffs,series=summary)

if __name__=='__main__':
    import json,sys
    with open(sys.argv[1]) as f:
        print(json.dumps(reduce_traces(json.load(f)),indent=2,sort_keys=True))
