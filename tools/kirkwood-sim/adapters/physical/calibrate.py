"""Aggregate reference fit, strictly separate from the event simulator's synthetic costs."""
from collections import defaultdict
import csv
from itertools import combinations
from statistics import median
import sys

from . import NS, observations, sessions

METRICS = ('irq_eth_per_s', 'poll_per_s', 'softirq_fraction', 'throughput_Bps',
           'smb_Bps', 'nfs_Bps', 'smb_pause_ns', 'dashboard_p95_ns', 'dashboard_p99_ns')
BY_FRAME = METRICS[:3]


def groups(rows, split):
    """Match offered loads, cache condition and instrumentation. Keep sessions separate."""
    buckets = defaultdict(list)
    plan = sessions()
    for x in rows:
        stage, family = plan[x['session']]
        if stage == split and family in ('mac', 'observer', 'tcp'):
            if x['status'] == 'success' and not x['context']['session_aborted']:
                buckets[x['load'], family, x['session']].append(x)
    return dict(sorted(buckets.items()))


def frames_per_second(x):
    w = x['window']
    return w['raw_deltas']['good_frames_sent'] * NS / w['denominators']['counter_ns']


def value(x, metric):
    return x['window']['metrics'][metric]


def fit(rows):
    fitted = {}
    for (load, family, _), group in groups(rows, 'train').items():
        if family != 'mac':
            continue
        build = group[0]['config']['kernel_sha']
        cold = [x for x in group if x['context']['cold_start']]
        for metric in METRICS:
            fitted[load, build, metric] = median(value(x, metric) /
                (frames_per_second(x) if metric in BY_FRAME else 1) for x in cold)
    return fitted


def validate(rows, model):
    for (load, _, sid), group in groups(rows, 'validation').items():
        cfg = group[0]['config']
        cold = [x for x in group if x['context']['cold_start']]
        for metric in METRICS:
            coef = model[load, cfg['kernel_sha'], metric]
            actual = [value(x, metric) for x in cold]
            predicted = [coef * (frames_per_second(x) if metric in BY_FRAME else 1)
                         for x in cold]
            errors = [abs(a-p) for a, p in zip(actual, predicted)]
            yield dict(load=load, session=sid, tx_usec=cfg['tx_usec'], metric=metric,
                       n=len(cold), minimum=min(actual), median=median(actual), maximum=max(actual),
                       predicted_median=median(predicted), mae=sum(errors)/len(errors),
                       mape_pct=100*sum(e/a for e, a in zip(errors, actual))/len(errors)
                       if min(actual) > 0 else None)


def replicas(rows):
    """Report dispersion and preference reversals vs the median ordering, cold pairs only."""
    for split in ('train', 'validation'):
        variants = defaultdict(dict)
        for (load, family, sid), group in groups(rows, split).items():
            variants[load, family][sid] = {x['index']:x for x in group if x['context']['cold_start']}
        for (load, family), runs in variants.items():
            for a, b in combinations(runs, 2):
                indices = sorted(runs[a].keys() & runs[b].keys())
                for metric in METRICS:
                    if metric == 'poll_per_s' and family == 'observer':
                        continue
                    left, right = [[value(runs[s][i], metric) for i in indices] for s in (a, b)]
                    diff = median(right) - median(left)
                    yield dict(load=load, family=family, a=a, b=b, metric=metric, n=len(indices),
                               a_median=median(left), b_median=median(right), delta=diff,
                               a_range=max(left)-min(left), b_range=max(right)-min(right),
                               inversions=sum((r-l)*diff < 0 for l, r in zip(left, right)),
                               ties=sum(l == r for l, r in zip(left, right)))


def tsv(rows, output):
    first = next(rows)
    writer = csv.DictWriter(output, list(first), delimiter='\t', lineterminator='\n')
    writer.writeheader()
    writer.writerow(first)
    writer.writerows(rows)


if __name__ == '__main__':
    records = observations()
    if sys.argv[1:] == ['--pairs']:
        tsv(replicas(records), sys.stdout)
    elif not sys.argv[1:]:
        tsv(validate(records, fit(records)), sys.stdout)
    else:
        sys.exit('usage: python3 -m adapters.physical.calibrate [--pairs]')
