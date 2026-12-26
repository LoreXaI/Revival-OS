# SPDX-License-Identifier: GPL-3.0-or-later
"""One H3 core. Retrospective comparisons, never fitted service times."""
import json
from statistics import median

from eth06 import gro, repeats
from eth06.sustained import review84


def ticks(values):
    """Linux /proc/stat through steal. Process and endpoint clocks overlap."""
    gro.require(len(values) == 8 and all(type(v) is int and v >= 0 for v in values)
                and sum(values) > 0, 'bad CPU bracket')
    busy = sum(values[i] for i in (0, 1, 2, 5, 6))
    return dict(total=sum(values), busy=busy, idle=values[3], iowait=values[4],
                softirq=values[6], busy_pct=100*busy/sum(values))


def capacity(amounts, durations, busy_s):
    """Fixed single-port dose for each NIC. No extrapolation across loads."""
    gro.require(len(amounts) == len(durations) == len(busy_s) == 2 and
                all(x > 0 for x in (*amounts, *durations, *busy_s)), 'capacities')
    # Fluid lower bound on duration if the independent legs share one CPU
    # without any extra work. Busy includes the entire single-port bracket.
    return dict(independent_MiB_s=sum(amounts)/max(durations),
                shared_core_MiB_s=sum(amounts)/max(*durations, sum(busy_s)),
                serial_MiB_s=sum(amounts)/sum(durations))


def free_load(data):
    groups = review84.physical(data, 256)
    by_id = {r['id']: r for r in data['rows']}
    gro.require(len(by_id) == 8, 'duplicate rows')
    result = {}
    for dual in groups[:2]:
        rows = [by_id[k] for k in dual['ids']]
        side = rows[0]['role']
        single = [g for g in groups[2:] if by_id[g['ids'][0]]['role'] == side]
        singles = [by_id[g['ids'][0]] for g in single]
        gro.require({r['port'] for r in singles} == {'ge0','ge1'}, 'single ports')
        clocks = {r['id']: ticks(r['nas_ticks']) for r in rows + singles}
        limits = capacity([256,256], [g['span_ns']/1e9 for g in single],
                          [clocks[r['id']]['busy']/100 for r in singles])
        actual = dual['body_MiB_s']
        result[side] = dict(actual_MiB_s=actual, estimates=limits,
            error_pct={k: 100*(v-actual)/actual for k,v in limits.items()},
            ports={r['port']: g['body_MiB_s'] for r,g in zip(singles,single)},
            cpu_windows=clocks, overlap=dual['overlap_fraction'],
            net={k:dual[k] for k in ('total_retrans','dsack_dups','total_rto','bytes_retrans')})
    return result


def compare(values, baseline):
    """Leave a whole historical F1 block out, including the other arm."""
    gro.require(len(values) == len(baseline) == 4, 'four blocks')
    def fold(i):
        own = values[:i]+values[i+1:]
        other = baseline[:i]+baseline[i+1:]
        return [median(own)-values[i], median(own+other)-values[i]]
    errors = [fold(i) for i in range(4)]
    return dict(observed=values, median=median(values), pooled=median(values+baseline),
                historical_span=[min(values),max(values)],
                loo_error=errors, loo_mae=[sum(map(abs,x))/4 for x in zip(*errors)])


def controls(blocks, rows):
    replay = repeats.series(blocks)
    # P4, HW1 and the F4-R score never enter the F1 controls.
    matched = {}
    for row in rows:
        if not row['session'].startswith('eth06-f1-repeats-'):
            continue
        flows = row['flows']
        n = len(flows)
        key = (row['session'], n)
        gro.require(key not in matched and row['offer_MiB_s']*n == 4 and
                    row['bytes_per_port']*n == 32*2**20 and
                    all(f['port']=='ge0' for f in flows), 'wrong F1 profile')
        matched[key] = gro.proxy(flows)
        gro.require(matched[key] == row['proxy'], 'proxy drift')
    gro.require(len(matched)==8, 'missing F1 arms')
    out = {}
    for direction, sets in replay['rows'].items():
        metrics = {}
        for arm,n in [('C',1),('B',2)]:
            data = [x[arm] for x in sets]
            metrics[arm] = dict(busy_ms_mib=[x['cpu_ns_per_MiB']/1e6 for x in data],
                                irq_mib=[x['irq_per_MiB'] for x in data])
            if direction == 'RX':
                proxies = [matched[(f'eth06-f1-repeats-b{i:02}',n)] for i in range(1,5)]
                metrics[arm]['tcp_per_processed'] = [x['data_per_processed'] for x in proxies]
        for arm,name,other in [('B','pair','C'),('C','single','B')]:
            out[direction.lower()+'-'+name] = {
                k:compare(v,metrics[other][k]) for k,v in metrics[arm].items()}
    return out


def report(root):
    def load(name):
        return json.loads((root/name).read_bytes())
    idle = load('p4-derived-v1/observation.json')
    quiet = ticks(idle['system_ticks'])
    gro.require(quiet['busy']==idle['busy_ticks'] and quiet['total']==idle['all_ticks']
                and quiet['busy_pct']==idle['cpu_pct'] and not idle['fit_allowed'], 'idle')
    blocks = load('repeats-v1/blocks.json')
    gro.require(repeats.series(blocks)==load('repeats-v1/review.json'), 'F1 replay')
    return dict(schema='eth06-core-84-v1', fit_allowed=False, idle=quiet,
                f1=controls(blocks,load('gro-v1/h3.json')),
                free_84a=free_load(load('turn84-v1/plateau-84a.json')),
                limits=['100 Hz global ticks. Never add nested clocks or subtract P4 idle.',
                        'Steady fluid scenarios at 256 MiB per port. End effects and background included.',
                        'F1 retrospective only. Held-out block errors in order: by arm, pooled direction.',
                        'F1 and P4 differ. Historical range is not a prediction interval.'])
