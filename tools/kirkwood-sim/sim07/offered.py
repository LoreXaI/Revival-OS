"""Finite open demand ceilings on the competing service. No fitted loss curve."""
from bisect import bisect_right
from itertools import product
from .model import Case, simulate, MIB
from .network import PROFILE

RATES = (2,8,12,16,18,*range(20,55),56,60,64,0)
SPANS = ((0,6),(1,6),(0,5))


def points():
    return product(('rx','nfs'), ('low','base','high'), RATES)


def run_point(point):
    service, variant, rate = point
    case = Case('smb1',mib=112,rival=service,variant=variant,rate=rate)
    r = simulate(case, detail=True)
    if r['duration_us'] <= max(end for _,end in SPANS)*1000000:
        raise ValueError('incomplete common horizon')
    data = r['sinks_us']
    intervals = []
    for start,end in SPANS:
        def count(actor):
            seq = data[actor]
            return bisect_right(seq,end*1000000)-bisect_right(seq,start*1000000)
        smb = count('primary')*MIB
        rival = count('rival')*PROFILE[service][0]
        intervals.append(dict(smb_B=smb, rival_B=rival, useful_MiB_s=(smb+rival)/MIB/(end-start)))
    return dict(service=service,variant=variant,cap=rate or None,windows=intervals)


def contrast(rows):
    results = []
    for service, variant in product(('rx','nfs'), ('low','base','high')):
        group = [r for r in rows if (r['service'],r['variant'])==(service,variant)]
        if [r['cap'] or 0 for r in group] != list(RATES):
            raise ValueError('missing or duplicate offer')
        # Both flows can straddle either edge in each of two runs.
        floor = 4*(MIB+PROFILE[service][0])
        def more(i,j):
            return all(a['smb_B']+a['rival_B']-b['smb_B']-b['rival_B'] > floor
                       for a,b in zip(i['windows'], j['windows'], strict=True))
        wins = [[a['cap'],b['cap']] for i,a in enumerate(group) for b in group[i+1:] if more(a,b)]
        free = group[-1]
        free_rate = free['windows'][0]['useful_MiB_s']
        # A plateau requires both components to match unpaced delivery at all edges.
        start = next(i for i in range(len(group)) if all(
            r['windows']==free['windows'] for r in group[i:]))
        below = group[start-1]
        gap = free_rate-below['windows'][0]['useful_MiB_s']
        results.append(dict(plateau=group[start]['cap'],below=below['cap'],
                            free_minus_below_MiB_s=gap,
                            break_even_ms_per_s=1000*gap/free_rate if gap>0 else None,
                            service=service,variant=variant,margin_B=floor,
                            over_free=[a for a,b in wins if b is None],all_inversions=wins,
                            free=group[-1]['windows'][0], best_raw=max(group, key=lambda x:x['windows'][0]['useful_MiB_s'])['cap']))
    return results


def edge_check(rate):
    # Post-hoc horizon test for the small raw NFS gain in the high-price group.
    c = Case('smb1',mib=400,rival='nfs',variant='high',rate=rate)
    r = simulate(c, detail=True)
    if r['duration_us'] <= 40000000:
        raise ValueError('incomplete follow-up')
    t = r['sinks_us']
    return dict(cap=rate or None, windows=[
        dict(end_s=end, smb_B=MIB*bisect_right(t['primary'],end*1000000),
             nfs_B=PROFILE['nfs'][0]*bisect_right(t['rival'],end*1000000))
        for end in (5,6,10,20,30,40)])


def run(jobs):
    rates = (40,41,42,0)
    if jobs == 1:
        rows = list(map(run_point,points()))
        longer = list(map(edge_check,rates))
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(jobs) as pool:
            rows = list(pool.map(run_point,points()))
            longer = list(pool.map(edge_check,rates))
    return dict(schema='sim07-offer-v1', unit='MiB/s payload, cap on rival only, null unpaced',
                clocks_s=SPANS, posthoc_nfs_high=longer, assumptions='GE0 SMB 1 MiB QD1 plus GE1. No loss or congestion loop.',
                sensitivity=contrast(rows), rows=rows)


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser()
    parser.add_argument('--jobs',type=int,default=1)
    print(json.dumps(run(parser.parse_args().jobs),indent=2,sort_keys=True))
