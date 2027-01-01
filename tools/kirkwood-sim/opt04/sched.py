#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""SCHED-01 observation model only. No polling, control or estimate of platter utilisation."""
import argparse
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REV = '57502cc2a34a9f1dad0ee3502554d20d5699aa83'
FILE = 'wiki/docs/testing/evidence/opt-04/v1/long.json'
PIN = 'a47614a20da132a3339d846db86b2b98f9cbe5ea9749c03f16e3f5776592657d'
P1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
TICKS = ('power_probe_ticks', 'smart_acquisition_ticks', 'cache_and_policy_ticks')
COUNTS = ('observed_wakes', 'power_probes', 'smart_acquisitions', 'smart_attempts')
IO = ('busy_ms', 'discards', 'flushes', 'reads', 'read_sectors', 'writes', 'written_sectors')


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def recent(age, limit):
    return type(age) in (float, int) and isfinite(age) and 0 <= age <= limit


def classify(*, power, power_age_s, host=None, internal=None, raid=None):
    """Three independent tri-state signals. Positive evidence survives missing peers."""
    flags = dict(raid=raid, internal=internal, host=host)
    require(all(v is None or type(v) is bool for v in flags.values()), 'three-valued flags')
    active = [k for k, v in flags.items() if v]
    unknown = [k for k, v in flags.items() if v is None]
    if power not in ('standby', 'spinning') or not recent(power_age_s, 75):
        unknown.append('power')
    elif power == 'standby' and active:
        # The observations may be asynchronous. Preserve the active signals.
        unknown.append('standby_with_activity')
    if active:
        state = active[0]
    elif unknown:
        state = 'unknown'
    else:
        state = 'standby' if power == 'standby' else 'quiet'
    return dict(state=state, active=active, uncertain=unknown)


def overlap(intervals):
    """Synthetic, same clock only. Combine half-open intervals once per signal."""
    points = {}
    for kind, a, b in intervals:
        require(kind in ('host', 'internal', 'raid') and type(a) is type(b) is int and 0 <= a < b,
                'invalid synthetic interval')
        points.setdefault(a, []).append((kind, 1))
        points.setdefault(b, []).append((kind, -1))
    duration = dict(host=0, internal=0, raid=0)
    count = duration.copy()
    union = multiple = triple = previous = 0
    for edge in sorted(points):
        span = edge-previous
        active = [k for k,v in count.items() if v]
        for k in active:
            duration[k] += span
        if active:
            union += span
        if len(active) >= 2:
            multiple += span
        if len(active) == 3:
            triple += span
        for kind, delta in points[edge]:
            count[kind] += delta
        previous = edge
    require(sum(duration.values()) == union+multiple+triple, 'overlap balance')
    return dict(by_signal=duration, union=union, at_least_two=multiple, all_three=triple)


def member_history(member, age):
    """A zero queue without both other observations is insufficient."""
    values = [member.get(k) for k in ('busy_pct','queue_milli','in_flight')]
    if not recent(age, 360) or any(type(v) is not int or v < 0 for v in values):
        return None
    return any(values)


def health(span, ticks, counts):
    require(span > 0 and set(ticks) == set(TICKS) and set(counts) == set(COUNTS), 'Health schema')
    # The published cache residual is signed. Never silently clamp its delta.
    require(all(type(v) is int and v >= 0 for v in counts.values()) and
            all(type(v) is int and (v >= 0 or k == 'cache_and_policy_ticks') for k,v in ticks.items())
            and sum(ticks.values()) >= 0, 'counter reset')
    def per(tick_key, count_key):
        n = counts[count_key]
        return round(ticks[tick_key]*10/n, 3) if n else None
    total = sum(ticks.values())
    return dict(health_span_s=span, counts=counts, ticks=ticks, health_cpu_ms=total*10,
                health_cpu_pct=round(total/span, 6),  # HZ100, one core
                power_cpu_ms_per_probe=per('power_probe_ticks','power_probes'),
                smart_cpu_ms_per_attempt=per('smart_acquisition_ticks','smart_attempts'))


def interval(left, right, recorded):
    seconds = round(right['uptime_s']-left['uptime_s'],2)
    span = right['health_s']-left['health_s']
    births = right['system_processes']-left['system_processes']
    require(0 < seconds <= 365 and seconds == recorded['elapsed_s'] and span == recorded['health_span_s']
            and births == recorded['system_births'] >= 0 and left['scheduled_role']==right['scheduled_role']
            and left['publication_utc_s'] < right['publication_utc_s'], 'split series')
    counts = [{k:b['counts'][k]-a['counts'][k] for k in COUNTS}
              for a,b in zip(left['disks'], right['disks'], strict=True)]
    require(counts == recorded['counts'] and all(v>=0 for r in counts for v in r.values()), 'member counts')
    ticks = {k:right['ticks'][k]-left['ticks'][k] for k in TICKS}
    require(ticks == recorded['ticks'], 'tick delta')
    result = health(span,ticks,{k:sum(r[k] for r in counts) for k in COUNTS})
    for key in ('power_cpu_ms_per_probe','smart_cpu_ms_per_attempt'):
        require(result[key]==recorded[key], 'mean')
    data = recorded['host_io']
    require(len(data)==2 and all(set(r)==set(IO) and all(type(v) is int and v>=0 for v in r.values())
                               for r in data), 'block counters')
    return dict(elapsed_s=seconds, global_births=births, host_io=[any(r.values()) for r in data],
                **result)


def replay(raw):
    # This digest binds the validating producer, which checked running SMART
    # status, same attempt, identities, freshness and MD clean/idle at edges.
    require(sha256(raw).hexdigest()==PIN, 'unattested input')
    source = json.loads(raw)
    edges = source['edges']
    require(source['p1']==P1 and source['source']=='B smart-monitor' and len(edges)==3, 'source')
    samples = []
    for edge in edges:
        age = edge['workload_age_s']
        role = edge['scheduled_role']
        require(type(role) is int and role in (0,1) and len(edge['members'])==len(edge['disks'])==2
                and recent(edge['uptime_s']-edge['health_s'],75), 'generation')
        states = []
        for i, d in enumerate(edge['disks']):
            history = member_history(edge['members'][i],age)
            states.append(dict(role=i, power=d['power'], power_age_s=d['power_age_at_edge_s'],
                host_history=history,
                **classify(power=d['power'], power_age_s=d['power_age_at_edge_s'],
                           host=history, internal=i==role, raid=False)))
        samples.append(dict(receipt=edge['receipt'], uptime_s=edge['uptime_s'], host_signal=edge['host_signal'],
                            workload_age_s=age, workload_window_s=edge['workload_window_s'], members=states))
    windows = [interval(a,b,w) for a,b,w in zip(edges[:-1], edges[1:], source['windows'], strict=True)]
    pooled = health(sum(w['health_span_s'] for w in windows),
                    {k:sum(w['ticks'][k] for w in windows) for k in TICKS},
                    {k:sum(w['counts'][k] for w in windows) for k in COUNTS})
    pooled.update(elapsed_s=round(sum(w['elapsed_s'] for w in windows),2),
                  global_births=sum(w['global_births'] for w in windows))
    return dict(schema='opt04-sched-1', commit=REV, path=FILE, sha256=PIN, p1=P1,
                observations=samples, windows=windows, pooled=pooled, continuous_overlap_s=None,
                limits=['not_continuous','workload_history_not_instantaneous',
                        'health_only_not_scheduler_or_system_cpu','no_idle_permission'])


def archived():
    return subprocess.check_output(['git','show',REV+':'+FILE], cwd=HERE)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,help='pinned public long.json instead of local git object')
    args = parser.parse_args()
    data = args.input.read_bytes() if args.input else archived()
    print(json.dumps(replay(data),sort_keys=True,indent=2))
