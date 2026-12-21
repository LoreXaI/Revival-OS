# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic thresholds only. Never write fitted parameters or alter an admission."""
import json
from pathlib import Path
import sys
from itertools import combinations
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from adapters.physical import calibrate as old
from mem03.closure import observer


def tie_fraction(x, y):
    """Minimum common relative radius to make two nonnegative point values meet."""
    if min(x,y) < 0:
        raise ValueError('negative point')
    return abs(x-y)/(x+y) if x+y else 0.


def historical():
    rows = old.observations()
    fitted = old.fit(rows)
    groups = {}
    for (load,kind,session), group in old.groups(rows,'train').items():
        if kind != 'mac':
            continue
        key = session.split('-')[0]
        build = group[0]['config']['kernel_sha']
        cold = [x for x in group if x['context']['cold_start']]
        if len(cold) < 2 or key in groups.setdefault(load, {}):
            raise ValueError('historical population')
        metrics = {}
        for m in old.METRICS:
            values = [old.value(x,m)/(old.frames_per_second(x) if m in old.BY_FRAME else 1)
                      for x in cold]
            if median(values) != fitted[load,build,m]:
                raise ValueError('not the archived reference')
            metrics[m] = values
        groups[load][key] = metrics
    comparisons = {}
    for load, variants in groups.items():
        comparisons[load] = {}
        for a,b in combinations(('r4','c1','c2'),2):
            metrics = {}
            for m in old.METRICS:
                x,y = variants[a][m],variants[b][m]
                metrics[m] = dict(tie_radius_pct=100*tie_fraction(median(x),median(y)),
                                  observed_ranges_overlap=max(min(x),min(y))<=min(max(x),max(y)),
                                  per_frame=m in old.BY_FRAME)
            comparisons[load][a+'_'+b] = metrics
    return comparisons


def samba():
    study = observer.report()
    controls = observer.stock.report(observer.load('aa.json'),observer.load('protocol-v1.json')['AA'])
    busy = controls['metrics']['busy_ns']
    contrasts = []
    for src,delta in zip(study['second_minus_first'],busy['paired'],strict=True):
        if delta != 10_000_000*src['observed_ticks']['busy']:
            raise ValueError('pair order')
        # Keep the frozen cap even when considering hypothetical gaps.
        cases = src['hypothetical_cpu_ns']['get']
        contrasts.append(dict(ids=src['ids'], observed_busy_delta_ns=delta,
                              min_abs_differential_to_cap_ns=max(0,abs(delta)-busy['cap']),
                              hypothetical_deltas_ns=cases,
                              within_fixed_cap_if_only_additive=[m for m,x in cases.items()
                                                               if abs(delta-x)<=busy['cap']]))
    return dict(cap_ns=busy['cap'],contrasts=contrasts,all_busy_pairs_within_cap=[
        m for m in study['cases'] if all(m in c['within_fixed_cap_if_only_additive'] for c in contrasts)])


def report():
    return dict(schema='eth06-observer-sensitivity-v1',fit_allowed=False,
                promotion=False, causal=False, inferred_guard_cost=None,
                frozen_aggregate=historical(), mem03_samba=samba())


if __name__ == '__main__':
    print(json.dumps(report(),indent=2,sort_keys=True,allow_nan=False))
