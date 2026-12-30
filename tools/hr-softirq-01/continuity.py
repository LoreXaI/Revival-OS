# SPDX-License-Identifier: GPL-2.0
"""Offline RX84 comparisons. Call only on already validated, single-dose data.

Boundaries of paced groups are identified by their byte ordinal, not by their
observed duration. Clock domains remain separate. No per-block significance.
"""
from collections import Counter
from itertools import accumulate
from math import hypot, sin, cos, tau
from statistics import median

MS = 10**6
THRESHOLDS = (1, 2, 4, 5, 6, 8, 10, 16, 32)


def require(ok):
    if not ok:
        raise ValueError('incompatible dose')


def phase(stamps):
    if not stamps:
        return None
    angles = [(ns % (10*MS)) * tau/(10*MS) for ns in stamps]
    return dict(r=hypot(sum(map(cos, angles)), sum(map(sin, angles)))/len(angles),
                bins_100us=sorted(Counter((s//100000) % 100 for s in stamps).items()))


def distribution(ids, marks, control, mib, base=None):
    """IDs denote the zero-based block being received; block 0 is startup."""
    values = sorted(marks[i]-marks[i-1] for i in ids)
    tails = {}
    for threshold in THRESHOLDS:
        slower = [x for x in values if x > threshold*MS]
        tails[threshold] = dict(n=len(slower), cumulative_ns=sum(slower),
                                excess_ns=sum(slower)-len(slower)*threshold*MS)
    out = dict(n=len(values), tails=tails,
               excess_2ms_ms_GiB=tails[2]['excess_ns']/MS*1024/mib)
    if not values:
        return out
    n = len(values)
    out.update(median_ns=median(values), p95_ns=values[(95*n-1)//100],
               p99_ns=values[(99*n-1)//100], max_ns=values[-1],
               p999_ns=values[(999*n-1)//1000] if n >= 1000 else None)
    slow = [i for i in ids if marks[i]-marks[i-1] > 2*MS]
    out['control_boundaries'] = dict(n=sum(i % control == 0 for i in ids),
                                     over2=sum(i % control == 0 for i in slow))
    for label, offset in [('start', -1), ('end', 0)]:
        stamps = [marks[i+offset] for i in slow]
        out[label+'_relative'] = phase(stamps)
        out[label+'_mono'] = None if base is None else phase([base+t for t in stamps])
    return out


def measure(gaps, first, *, control=16, burst=0, base=None, cpu_ns=None, busy_ticks=None):
    require(control in (13, 16) and burst in (0, 8) and type(first) is int and first > 0)
    require(len(gaps)+1 in (16, 256, 4096) and all(type(g) is int and g > 0 for g in gaps))
    require(base is None or type(base) is int and base > 0)
    marks = list(accumulate(gaps, initial=first))
    mib = len(marks)//16
    ids = list(range(1, len(marks)))
    groups = {'all': ids}
    if burst:
        groups.update(internal=[i for i in ids if i % burst],
                      boundary=[i for i in ids if not i % burst])
    result = dict(mib=mib, first_block_ns=first, elapsed_ns=marks[-1],
                  delivered_MiB_s=mib*1e9/marks[-1],
                  steady_MiB_s=(mib-1/16)*1e9/(marks[-1]-first), control=control, burst=burst)
    for k, v in groups.items():
        result[k] = distribution(v, marks, control, mib, base)
    if cpu_ns is not None:
        require(type(cpu_ns) is int and cpu_ns > 0)
        result['process_ms_MiB'] = cpu_ns/MS/mib
    if busy_ticks is not None:
        require(type(busy_ticks) is int and busy_ticks >= 0)
        result['frame_ms_MiB'] = busy_ticks*10/mib
    return result


def rx84(record, *, control=16, burst=0, busy_ticks=None):
    result = measure(record['gaps_ns'], record['elapsed_ns']-sum(record['gaps_ns']),
                     control=control, burst=burst, base=record['start_mono_ns'],
                     cpu_ns=record['cpu_ns'], busy_ticks=busy_ticks)
    require(result['mib'] == record['mib'] and 0 < record['first_ns'] <= result['first_block_ns'])
    return result


def probe_cost(off1, obs, off2):
    """16 or 256 MiB OFF/ON/OFF. Same mode and endpoint must be bound upstream."""
    require(all(r['mib'] == off1['mib'] and r['mib'] in (16, 256) and r['control'] == off1['control'] and not r['burst']
                for r in (off1, obs, off2)))
    a, on, b = [r['elapsed_ns'] for r in (off1, obs, off2)]
    margin = max(max(a, b)*.05, abs(a-b))
    return dict(delta_from_slower_off_ns=on-max(a, b), noise_or_5pct_ns=margin,
                within_envelope=on-max(a, b) <= margin,
                ratios=[on/a, on/b])


def contrast(ref1, trial1, trial2, ref2):
    """Two order-reversed pairs. Signs positive for improvements.

    Call per endpoint, workload and protocol after excluding errors and
    incomplete exposures. Results are one input to PLAN, never an approval.
    """
    series = ref1, trial1, trial2, ref2
    require(all(x['mib'] == 256 and x['control'] == ref1['control']
                and x['burst'] == ref1['burst'] for x in series))
    part = 'internal' if ref1['burst'] else 'all'
    result = {}
    for label in ('excess_2ms_ms_GiB', 'p99_ns', 'steady_MiB_s', 'delivered_MiB_s',
                  'frame_ms_MiB', 'process_ms_MiB'):
        source = [r[part] if label in r[part] else r for r in series]
        if not all(label in r for r in source):
            continue
        a, b, d, c = [r[label] for r in source]
        sign = 1 if label.endswith('MiB_s') else -1
        changes = [sign*(b-a), sign*(d-c)]
        noise = max(abs(c-a), 20/256 if label == 'frame_ms_MiB' else 0)
        result[label] = dict(benefit=changes, reference_span=noise,
                             repeatable_direction=all(t > 0 for t in changes) and median(changes) > noise,
                             adverse_direction=all(t < 0 for t in changes) and -median(changes) > noise,
                             percent=[100*v/base if base else None for v, base in zip(changes, (a, c))])
    return result
