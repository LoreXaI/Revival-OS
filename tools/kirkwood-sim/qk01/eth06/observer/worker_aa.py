"""Descriptive stock-only APP-v2 reduction. No fit or patch qualification."""
from itertools import permutations
from pathlib import Path
from statistics import median
import json
import sys

from . import app_v2 as v

M = 10**6
# Frozen MEM-02 transfer hypothesis. Not an observed worker saving.
DIRECT_NS = 6 * 17_181_512 + 1_976_375


def sensitivity(deltas, margin_ns):
    """Reuse four *different* ordered residuals. Do not generate any new samples."""
    signs = [-1 if o.index('A') < o.index('B') else 1 for o in v.ORDERS]
    result = []
    for effect in (0, DIRECT_NS//v.TICK*v.TICK, DIRECT_NS, (DIRECT_NS//v.TICK+1)*v.TICK):
        gains = [[effect + sign*d for sign,d in zip(signs, trial)]
                 for trial in permutations(deltas,4)]
        medians = [[median(g for g,s in zip(row,signs) if s == order)
                    for order in (-1,1)] for row in gains]
        hits = [min(row)>0 and min(m)>margin_ns for row,m in zip(gains,medians)]
        result.append(dict(effect_ns=effect, placements=len(gains),
                           all_positive=sum(min(row)>0 for row in gains),
                           both_orders_and_positive=sum(hits),
                           weakest_order_median_ns=v.dispersion([min(m) for m in medians])))
    return result


def summarize(values):
    diffs = [b-a for a,b in zip(values[::2],values[1::2])]
    return dict(observed_ms=v.dispersion(values), delta_ms=diffs, drift_ms=values[-1]-values[0],
                paired_ms=v.dispersion(diffs), absolute_ms=v.dispersion(list(map(abs,diffs))),
                delta_ms_per_MiB=[x/49 for x in diffs],
                observed_ms_per_MiB=v.dispersion([x/49 for x in values]),
                second_half_minus_first_ms=median(values[6:])-median(values[:6]))


def report(reduced, components, design):
    v.need(reduced['decision']=='suspended' and not reduced['fit_allowed']
           and reduced['completed']==12 and reduced['benchmark_dashboard'] is False,
           'expected original closed OFF batch')
    samples = reduced['samples']
    v.need([s['id'] for s in samples]==[r['id'] for r in design['schedule'][:12]], 'schedule')
    keys = [k for k in v.LIMITS if k!='dashboard_p95_ns']
    v.need(v.control(samples,keys)==reduced['aa'], 'original reduction mismatch')
    values = []
    for r,c in zip(samples,components,strict=True):
        v.need(r['id']==c['id'] and c['seal']==reduced['manifest_sha256'][r['id']], 'manifest')
        u,k = (c['worker_ticks'][name]*10 for name in ('user','system'))
        worker, busy = r['worker_busy_ns']//M,r['busy_ns']//M
        cpu = [x*10 for x in r['cpu_delta']]
        v.need(u+k==worker and busy==sum(cpu[i] for i in [0,1,2,5,6]), 'CPU')
        for side in ('nas','pc'):
            d, n = c['tcp'][side], r['network'][side]
            v.need(d['total_retrans']==n['retrans_segments'] and
                   d['total_rto']==n['total_rto'] and d['bytes_retrans']==n['retrans_B'], 'TCP')
        values.append(dict(worker=worker,worker_user=u,worker_system=k,busy=busy,
                           busy_less_worker=busy-worker,user=cpu[0],system=cpu[2],softirq=cpu[6]))
    costs = {k:summarize([r[k] for r in values]) for k in values[0]}
    trial = {}
    for key in ('worker','busy'):
        limit = reduced['aa']['limits'][key+'_busy_ns' if key=='worker' else 'busy_ns']['margin']
        trial[key]=sensitivity([d*M for d in costs[key]['delta_ms']],limit)
    return dict(costs=costs, ordered_placements=trial,
                throughput_MiB_s=v.dispersion([49e9/s['elapsed_ns'] for s in samples]),
                coverage_ppm=v.dispersion([s['worker_coverage_min_ppm'] for s in samples]),
                original_decision=reduced['decision'], authorizes_load=False, fit_allowed=False)


if __name__ == '__main__':
    root=Path(sys.argv[1])
    doc=report(*(json.loads(p.read_bytes()) for p in (root/'reduced.json',root/'components.json',
                    root.parent/'app-standby-v2/app-v2.json')))
    v.need(doc==json.loads((root/'worker.json').read_bytes()), 'unexpected report')
    print(json.dumps(doc['costs']['worker'],indent=2))
