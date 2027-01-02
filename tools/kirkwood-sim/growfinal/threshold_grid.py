# SPDX-License-Identifier: GPL-3.0-or-later
"""GROW-THRESHOLD-01. Exact prefix accounting on the GROW-FINAL-02 calendar."""
import json

import numpy as np

from .goals import early_stops, require

PAGES = (32, 64, 96, 128)
SIZES = tuple(range(1024, 16385, 128))
LABELS = ('G512',) + tuple('M%g' % (k/1024) for k in SIZES)
PRINCIPAL = ('G512', 'M16', 'M8', 'M4', 'M2', 'M1')
ENDS = np.arange(4, 264*1024+1, 4)
EPS = 1e-8
PRICE = (1.024, 5.12, 35.84)
FIELDS = ('jobs tail_KiB p50 p95 max mean_issued_KiB wide_useful_pct '
          'more_than_M16_pct mean_added_vs_M16_KiB max_added_vs_M16_KiB '
          'worst_phase_mean_tail_KiB best_phase_mean_tail_KiB').split()


def prefixes(page, threshold, tail, ends):
    """KiB. Count the emission at m iff the consumed range includes m."""
    first = page*4 + threshold
    marks = np.r_[0, 64, np.arange(128, first, 128), first,
                  np.arange(first+640-tail, ENDS[-1], 512)]
    jobs = np.searchsorted(marks, ends, side='left')
    issued = np.r_[0, np.cumsum(np.where(marks < first, 128, 512))][jobs]
    require((issued >= ends).all(), 'prefix not covered')
    return jobs, issued-ends, np.maximum(ends-first-128, 0)


def profiles():
    # A row gives one prefix every page. We condition on the stop point
    # rather than imposing a universal frequency of early abandonment.
    yield 'all', slice(None), None
    yield 'short', slice(0, 4096), None
    yield 'preview', slice(0, 512), None
    yield 'long', slice(4096, None), None
    yield 'inverse', slice(None), 1./ENDS
    for stop in (16,20,264):
        yield str(stop), slice(stop*256-1,stop*256), None


def summary(data, base, window, weights):
    jobs, tail, wide = (x[:,window] for x in data)
    delta = tail-base[:,window]
    full = ENDS[window]
    if weights is None:
        phase_mean = tail.mean(axis=1)
        means = [v.mean() for v in (jobs,wide,delta>0,delta)]
        size = full.mean()
        hist = np.bincount(tail.ravel())
    else:
        phase_mean = np.sum(tail*weights,axis=1)/weights.sum()
        means = [(v*weights).sum()/len(PAGES)/weights.sum() for v in (jobs,wide,delta>0,delta)]
        size = (weights*full).sum()/weights.sum()
        hist = np.bincount(tail.ravel(), weights=np.tile(weights,len(PAGES)))
    avg = phase_mean.mean()
    p50,p95 = np.searchsorted(hist.cumsum(), hist.sum()*np.array([.5,.95]))
    return [means[0], avg, p50, p95, tail.max(), (size+avg)/means[0],
            means[1]*100/size, means[2]*100, means[3], delta.max(), phase_mean.max(), phase_mean.min()]


def pareto(vector):
    """Minimise both columns, keep exact ties. Discard only strict dominations."""
    d = vector[:,None,:]-vector[None,:,:]
    return ~((d<=EPS).all(axis=2) & (d < -EPS).any(axis=2)).any(axis=0)


def ties(values, labels):
    return [m for m,x in zip(labels, values, strict=True) if x <= min(values)+EPS]


def frontier(table):
    a = np.asarray(table, dtype=float)
    xy = a[:,:2]
    choices = {}
    ix = [LABELS.index(m) for m in PRINCIPAL[1:]]
    for price in PRICE:
        cost = xy[:,0]*price+xy[:,1]
        r = cost-cost[1:].min()
        choices[str(price)] = dict(best_E=ties(cost[1:], LABELS[1:]),
                                   best_five=ties(cost[ix], PRINCIPAL[1:]),
                                   excess_KiB=np.round(r,5).tolist())
    # Adjacent price for reducing the threshold by one step, undefined
    # if this saves no nominal jobs. Main comparisons use the same pairs.
    def step(i,j):
        saved,inv_tail = xy[i]-xy[j]
        return [round(float(saved),5),round(float(-inv_tail),5),
                None if saved<=EPS else round(float(-inv_tail/saved),5)]
    return dict(rows=np.round(a,5).tolist(),
                pareto_E=[k for k,v in zip(LABELS[1:],pareto(xy[1:]),strict=True) if v],
                pareto_all=[k for k,v in zip(LABELS,pareto(xy),strict=True) if v],
                step_down=[step(i,i-1) for i in range(2,len(LABELS))],
                half=[step(i,j) for i,j in zip(ix,ix[1:])], prices=choices)


def grid():
    old = early_stops()['phases_pages']
    inputs = {k: [] for k,_,_ in profiles()}
    detail = {}
    phase_cost = {k: [] for k,_,_ in profiles()}
    def produce(threshold,tail):
        return tuple(np.stack(col) for col in zip(*[prefixes(p,threshold,tail,ENDS)
                                                     for p in PAGES], strict=True))
    base = produce(SIZES[-1],256)
    for i,m in enumerate(LABELS):
        j,t,w = produce(SIZES[-1],128) if not i else produce(SIZES[i-1],256)
        if m in ('G512','M16'):
            for z,p in enumerate(PAGES):
                for stop, nj, nt in old[str(p)]['G512' if not i else 'E256']['at_stop']:
                    require((j[z,stop//4-1],t[z,stop//4-1])==(nj,nt),'archived prefix')
        if m in PRINCIPAL:
            detail[m] = {}
            for z,p in enumerate(PAGES):
                detail[m][str(p)] = [[n,int(j[z,n//4-1]),int(t[z,n//4-1])] for n in
                                     (128,132,256,1024,1152,1156,1280,1536,1664,1668,1792,
                                      2048,4096,8192,16384,16576,20480,270336)]
        for k,window,weight in profiles():
            row = summary((j,t,w),base[1],window,weight)
            inputs[k].append(row)
            # Phase-resolved sensitivity at the reference price.
            c = j[:,window]*PRICE[1]+t[:,window]
            phase_cost[k].append(np.average(c,weights=weight,axis=1))
    output = {}
    for k,data in inputs.items():
        output[k] = frontier(data)
        output[k]['phase_winners_5.12'] = [ties(row[1:],LABELS[1:]) for row in np.array(phase_cost[k]).T]
    return dict(grid_KiB=[4,264*1024,4],phases_pages=PAGES,labels=LABELS,columns=FIELDS,
                price_KiB_per_job=PRICE, step_columns=['jobs_saved','extra_KiB','KiB_per_job_saved'],
                step_down_from=LABELS[2:], half_from=PRINCIPAL[1:-1],
                cases=output,stop_columns=['stop_KiB','jobs','tail_KiB'],events=detail)


if __name__ == '__main__':
    print(json.dumps(grid(),sort_keys=True,separators=(',',':'),allow_nan=False))
