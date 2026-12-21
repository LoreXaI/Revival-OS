# SPDX-License-Identifier: GPL-3.0-or-later
"""One-shot scoring of an already checked, anonymized F1 projection. No acquisition."""
import argparse
import json
from pathlib import Path
from statistics import median
from calibration import fields, quantity, sha
from k6.common import decode, digest, require
from eth06.f5 import error
from eth06.rx_plan import MODELS, MSS, SESSION, TOTAL, forecast

PIN = 'f6d975c59234139b891c7306e9da40a3b8c56057839c97a38426ea98a404ba00'
BASE = 'id arm status'.split()
FLAGS = 'verified rate_match headroom'.split()
METRICS = ('releases send_calls pair_gap_max_ns acked_B received_B data_segs_out '
           'total_retrans bytes_retrans dsack_dups total_rto host_loss_probes').split()


def mixtures(n, size):
    """Count all size histograms over the stipulated alphabet, not packet order.

    s = count(456)+count(1448), t = count(1368)+count(1448).
    E=(B-376n)/16=5s+62t. Given s,t in [0,n], count(1448) can take
    max(0,s+t-n)..min(s,t). Across solutions s drops by 62 while t rises by 5.
    Summing the widths algebraically avoids a loop over untrusted counter values.
    """
    def positive(first, step, count):
        m = min(count, max(0, (first + step - 1)//step))
        return m*first - step*m*(m-1)//2

    require(quantity(n) > 0, 'need retransmissions')
    e, extra = divmod(quantity(size) - 376*n, 16)
    if extra or e < 0:
        return 0
    lo = max(0, (e-5*n+61)//62)
    t = lo + (3*e-lo)%5
    k = (min(n,e//62)-t)//5 + 1
    if k <= 0:
        return 0
    s = (e-62*t)//5
    return (k*(1+s) - 31*k*(k-1) - positive(s-t,67,k) - positive(s+t-n,57,k))


def measure(row, expected, plan):
    require(row['id'] == expected['id'] and row['arm'] == expected['arm'], 'row order')
    result = dict(expected, masked=[], informative=False)
    if row['status'] in ('invalid','interrupted','unstarted'):
        fields(row,BASE)
        result['masked'].append(row['status'])
        return result
    fields(row, BASE + FLAGS + METRICS + ['writes_B','mss_B'])
    require(row['status']=='complete', 'status')
    arm = plan['arms'][row['arm']]
    for name in FLAGS:
        require(type(row[name]) is bool, 'boolean flags')
        if not row[name]:
            result['masked'].append(name)
    for name in METRICS:
        if row[name] is not None:
            quantity(row[name])
    for key, values in [('writes_B',arm['writes_B']),('mss_B',[MSS,MSS])]:
        require(type(row[key]) is list and len(row[key])==2, key)
        if [quantity(v) if v is not None else None for v in row[key]] != values:
            result['masked'].append(key)
    for key, target in [('releases',512),('send_calls',1024),('acked_B',TOTAL),('received_B',TOTAL)]:
        if row[key]!=target:
            result['masked'].append(key)
    n, size = row['total_retrans'], row['bytes_retrans']
    if n is None or size is None:
        result['masked'].append('retransmission counters')
    if result['masked']:
        return result
    sent = row['data_segs_out']
    require((n==0)==(size==0) and n<=size and (sent is None or sent>=n), 'inconsistent counters')
    result.update(n=n, size_B=size, pair_gap_max_ns=row['pair_gap_max_ns'],
                  diagnostic_errors=dict(
                      segments=error(plan['expected_data_segs_out_minus_total_retrans'],
                                     None if sent is None else sent-n),
                      socket_dsack=error(n,row['dsack_dups']),
                      host_loss_probes=error(n,row['host_loss_probes']),
                      socket_rto=error(0,row['total_rto'])))
    if n:
        predictions = arm['predicted_mean_B']
        result.update(informative=True, mean_B=size/n, histograms=mixtures(n,size),
                      exact=[model for model in MODELS if predictions[model]*n == size],
                      errors_B={m:error(predictions[m],size/n) for m in MODELS})
    return result


def compare(pair,plan):
    a,b = sorted(pair,key=lambda row:row['arm'])
    if not (a['informative'] and b['informative']):
        return None
    d = b['size_B']*a['n'] - a['size_B']*b['n']
    denom = a['n']*b['n']
    return dict(observed_B_minus_A=d/denom, models={
        m:dict(exact=val*denom==d, rank='tie' if d==0 and val==0 else
               'abstain' if val==0 else 'observed_tie' if d==0 else
               'same' if val*d>0 else 'inverted')
        for m,val in plan['mean_B_delta_B_minus_A'].items()})


def summary(rows):
    if not rows:
        return None
    means = [row['mean_B'] for row in rows]
    metrics = {}
    for model in MODELS:
        e = [r['errors_B'][model] for r in rows]
        metrics[model] = dict(mae_B=sum(v['absolute'] for v in e)/len(e),
                              max_abs_B=max(v['absolute'] for v in e),
                              mape_pct=sum(v['absolute_pct'] for v in e)/len(e),
                              exact=sum(model in r['exact'] for r in rows))
    return dict(n=len(rows), range_B=[min(means),max(means)], median_B=median(means),
                models=metrics)


def review(data):
    plan = forecast()
    require(digest((json.dumps(plan,sort_keys=True,indent=2)+'\n').encode())==PIN, 'forecast drift')
    fields(data,'session_id source_manifest_sha256 fit_allowed rows'.split())
    sha(data['source_manifest_sha256'])
    require(data['session_id']==SESSION and data['fit_allowed'] is False, 'reserve identity')
    rows = [measure(r,p,plan) for r,p in zip(data['rows'], plan['rows'], strict=True)]
    pairs = [compare(rows[i:i+2],plan) for i in (0,2,4)]
    informative = [r for r in rows if r['informative']]
    covered = sum(not r['masked'] for r in rows)
    both = [p for p in pairs if p is not None]
    verdict = 'insufficient'
    if covered == 6 and len(both)>=2:
        verdict = next((m for m in MODELS if all(m in r['exact'] for r in informative)
                        and all(p['models'][m]['exact'] for p in both)), 'mixed')
    return dict(schema='eth06-rx-score-v1', session_id=SESSION, forecast_sha256=PIN,
                source_manifest_sha256=data['source_manifest_sha256'], fit_allowed=False,
                promotion=False, timing_eligible=False, rows=rows, pairs=pairs, covered=covered,
                informative=len(informative), informative_pairs=len(both), conditional_geometry=verdict,
                by_arm={arm:summary([r for r in informative if r['arm']==arm]) for arm in 'AB'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('projection',type=Path)
    parser.add_argument('sha256')
    parser.add_argument('--synthetic',action='store_true')
    args=parser.parse_args()
    raw=args.projection.read_bytes()
    require(digest(raw)==sha(args.sha256), 'projection digest')
    result=review(decode(raw))
    result.update(projection_sha256=args.sha256, synthetic=args.synthetic)
    print(json.dumps(result, indent=2, sort_keys=True))
