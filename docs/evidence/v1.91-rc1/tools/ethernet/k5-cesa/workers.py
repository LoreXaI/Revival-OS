"""Anonymous observations of the isolated process group. No per-request attribution."""

from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import k5_export as k


TASK = {'utime': 'ut', 'stime': 'st', 'cutime': 'cut', 'cstime': 'cst',
        'threads': 'threads', 'minor_faults': 'minflt', 'major_faults': 'majflt',
        'rss_kib': 'VmRSS', 'hwm_kib': 'VmHWM', 'anon_kib': 'RssAnon',
        'leader_vcs': 'voluntary_ctxt_switches', 'leader_ivcs': 'nonvoluntary_ctxt_switches'}
SAMPLE = ('sample', 'begin_ns', 'end_ns', 'missed', 'observer_cpu_ns', 'cesa_irq')
RATES = ('utime', 'stime', 'minor_faults', 'major_faults', 'leader_vcs', 'leader_ivcs')


def anonymize(raw):
    """Match stable (pid,starttime) locally and discard both before returning."""
    seen, master, records = {}, None, []
    for r in raw:
        k.check(r['hz'] == 100 and r['master'] > 1, 'sample clock or group')
        clean = {key: r.get(key) for key in SAMPLE}
        tasks = []
        unstable = 0
        for g in r['groups']:
            if not g['stable']:
                unstable += 1
                continue
            key = g['pid'], g['start']
            if g['pid'] == r['master']:
                master = master or key
                k.check(key == master and g['alias'] == 1, 'master changed')
                role, number = 'master', 0
            else:
                role = 'child' if g['ppid'] == r['master'] else 'other'
                number = seen.setdefault(key, len(seen) + 1)
            task = {out: g.get(name) for out, name in TASK.items()}
            tasks.append(k.reasons(dict(task, ordinal=number, role=role), 'not_observed'))
        k.check(any(t['role'] == 'master' for t in tasks), 'missing stable master')
        clean.update(unstable=unstable, tasks=sorted(tasks, key=lambda x: x['ordinal']))
        records.append(k.reasons(clean, 'not_observed'))
    return records


def matching(data):
    """Pair only consecutive samples with the same stable identity and role."""
    prev = {}
    seen = {0}
    groups = []
    for i, row in enumerate(data):
        k.check(set(row) == {*SAMPLE, 'unstable', 'tasks', 'missing_reason'}, 'sample fields')
        k.check(row['sample'] == i and row['begin_ns'] <= row['end_ns'], 'sample bounds')
        for field in (*SAMPLE, 'unstable'):
            if field != 'cesa_irq' or row[field] is not None:
                k.count(row[field])
        k.check(row['missing_reason'] == ({} if row['cesa_irq'] is not None else
                                           {'cesa_irq': 'not_observed'}), 'sample coverage')
        if i:
            k.check(data[i-1]['end_ns'] <= row['begin_ns'], 'sample overlap')
        now = k.unique((g['ordinal'], g) for g in row['tasks'])
        k.check(0 in now, 'missing master')
        if i:
            k.check(data[i-1]['observer_cpu_ns'] <= row['observer_cpu_ns'], 'sampler CPU regression')
        for ordinal, g in now.items():
            k.count(ordinal)
            k.check(ordinal in seen or ordinal == len(seen), 'noncanonical ordinal')
            seen.add(ordinal)
            k.check(set(g) == {*TASK, 'role', 'ordinal', 'missing_reason'}, 'task fields')
            k.check(g['role'] in (('master',) if ordinal == 0 else ('child', 'other')), 'group role')
            for key in TASK:
                if g[key] is not None:
                    k.count(g[key])
            k.check(g['missing_reason'] == {key: 'not_observed' for key in TASK if g[key] is None},
                    'task coverage')
        if i:
            matches = sorted(n for n in prev.keys() & now.keys() if prev[n]['role'] == now[n]['role'])
            groups.append((prev, now, matches))
        prev = now
    return groups


def summarize(data, supervisor):
    groups = matching(data)
    cpu = Counter()
    coverage = Counter()
    edges = []
    for i, (a, b, same) in enumerate(groups):
        matched = []
        for n in same:
            role = b[n]['role']
            for field in RATES:
                if None in (a[n][field], b[n][field]):
                    continue
                cpu[role, field] += k.delta(a[n][field], b[n][field])
                coverage[role, field] += 1
            coverage[role] += 1
            matched.append(n)
        edges.append(dict(first=i, last=i+1, matched=matched,
                          appeared=len(b)-len(same), disappeared=len(a)-len(same)))
    def measured(role, field):
        if coverage[role] and coverage[role, field] == coverage[role]:
            return cpu[role, field]
        return None

    def own(role):
        u, s = measured(role, 'utime'), measured(role, 'stime')
        return (u+s)*10_000_000 if None not in (u, s) else None

    children = [[t for t in s['tasks'] if t['role'] == 'child'] for s in data]
    peaks = [t['rss_kib'] for group in children for t in group if t['rss_kib'] is not None]
    sums = [sum(t['rss_kib'] for t in group) for group in children
            if group and all(t['rss_kib'] is not None for t in group)]
    irq = [s['cesa_irq'] for s in data]
    valid = len(irq) > 1 and None not in irq and all(a <= b for a,b in zip(irq, irq[1:]))
    for key in ('host_launch_ns', 'host_reaped_ns'):
        if supervisor.get(key) is not None:
            k.count(supervisor[key])
    k.check(supervisor.get('exit_code') is None or type(supervisor['exit_code']) is int, 'sampler exit')
    result = dict(clock='nas-monotonic', clk_tck=100, coverage='adjacent_only',
                  samples=len(data), missed=sum(r['missed'] for r in data),
                  unstable=sum(r['unstable'] for r in data),
                  elapsed_ns=(data[-1]['begin_ns']-data[0]['begin_ns']) if groups else None,
                  max_read_ns=max((s['end_ns']-s['begin_ns'] for s in data), default=None),
                  irq37_delta=irq[-1]-irq[0] if valid else None,
                  observer_cpu_at_last_ns=data[-1]['observer_cpu_ns'] if data else None,
                  master_cpu_ns=own('master'), child_cpu_ns=own('child'), other_cpu_ns=own('other'),
                  child_matches=coverage['child'], child_minor_faults=measured('child', 'minor_faults'),
                  child_major_faults=measured('child', 'major_faults'),
                  child_rss_peak_kib=max(peaks, default=None), child_rss_sum_peak_kib=max(sums, default=None),
                  child_leader_vcs=measured('child', 'leader_vcs'),
                  child_leader_ivcs=measured('child', 'leader_ivcs'),
                  runqueue_ns=None, host_launch_ns=supervisor.get('host_launch_ns'),
                  host_reaped_ns=supervisor.get('host_reaped_ns'), exit_code=supervisor.get('exit_code'),
                  records=data, adjacent=edges)
    return k.reasons(result, 'no_coverage', runqueue_ns='not_observed')


def load(case):
    path = case / 'workers.jsonl'
    raw = [k.decode(line) for line in path.read_bytes().splitlines()] if path.exists() else []
    info = case / 'worker-sampler.json'
    supervisor = k.decode(info.read_bytes()) if info.exists() else {}
    return summarize(anonymize(raw), supervisor)


def intersections(data, flows):
    """Use only NAS monotonic boundaries. Never prorate ticks at the two edges."""
    result = []
    groups = matching(data)
    for flow in flows:
        left, right = flow['start_ns'], flow['end_ns']
        row = dict(flow_id=flow['flow_id'], start_ns=left, end_ns=right,
                   first_sample=None, last_sample=None, child_cpu_ns=None,
                   inner_span_ns=None, child_matches=None, irq37_delta=None)
        if left is not None and right is not None:
            inside = [i for i, s in enumerate(data) if left <= s['begin_ns'] <= s['end_ns'] <= right]
            if len(inside) > 1:
                lo, hi = inside[0], inside[-1]
                row.update(first_sample=lo, last_sample=hi,
                           inner_span_ns=data[hi]['begin_ns'] - data[lo]['end_ns'])
                irq = [s['cesa_irq'] for s in data[lo:hi+1]]
                if None not in irq and all(a <= b for a,b in zip(irq,irq[1:])):
                    row['irq37_delta'] = irq[-1] - irq[0]
                ticks, pairs, complete = 0, 0, True
                for a, b, same in groups[lo:hi]:
                    for ordinal in same:
                        if a[ordinal]['role'] == 'child':
                            pairs += 1
                            for field in ('utime', 'stime'):
                                if None in (a[ordinal][field], b[ordinal][field]):
                                    complete = False
                                else:
                                    ticks += k.delta(a[ordinal][field], b[ordinal][field])
                row['child_matches'] = pairs
                row['child_cpu_ns'] = ticks * 10_000_000 if pairs and complete else None
        result.append(k.reasons(row, 'insufficient_joint_coverage'))
    return result
