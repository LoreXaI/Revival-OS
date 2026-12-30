#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""OPT-03. Reuse idle S7 and GE0 OBS704. Offline only, all intervals in ns.

Root role from the archived map; S7.3 identifies a creator, not an exec
or a persistent PPID. No credit for descendants already alive at capture
start. Only intervals bounded by two switches enter elapsed current time.
A cycle is measured between matching direct births. A creation cohort is
reported separately: watchdogs may leave it after the next cycle began.
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import family
import idle

check = family.check
EVIDENCE = Path(__file__).resolve().parents[2] / 'wiki/docs/testing/evidence'
PINS = {
    'opt-03/idle-v1/idle.json': '6d76bc1cae44c88cb3350be4a74991a4fde1b0b76f7f92c1c9a09530203903cf',
    'hr-softirq-01/v2/ge0.json': 'ece8c64f2c0ff3cda5cebbf42f52ce28c7c17684c2a57b9f856d57ad441bb415',
    'opt-03/lcd-v1/runs.json': '85e81ef29f1d1bb62fef32838b7ed8408a8ba15c692f60f83fd987da793cd964',
}
IDENTITY = 'f8a95b4dd9ae8d9aaca36b8e21233b78612afcaf8425422b0153aa3980534406'
SCRIPT = '7ca4d7ccfa417e5e47ddcc97ba4b842d3b15bb67b076480aa786d54cb2777d9c'
DEAD = idle.DEAD  # 6.12.119 include/linux/sched.h, S7.1 records raw prev_state.


def grouped(children, node):
    """Descendants need not be adjacent in S7.3 order (asynchronous lane)."""
    members = [node]
    for i in members:
        members.extend(children.get(i, []))
    return sorted(members)


def signature(children, node):
    """Depth-first child counts describe the ordered creation tree."""
    return [len(children.get(node, []))] + [
        n for k in children.get(node, []) for n in signature(children, k)]


OPENING = [2, 0, 0]      # compatible with parsing the previous PIC result
CACHED = [1, 3, 0, 0, 0]  # compatible with fan_cached_temp and fan_disk_path
POLL = [1, 1, 0]         # compatible with timeout around chassis-poll


# The seven subtrees fit health.c (locks, identities, policy, standby-aware
# probes). This is a label on a shape, not proof of an exec or ATA operation.
POLICY = [10, 0, 2, 3, 14] + [0]*17 + [2, 0, 0, 14] + [0]*20
ASYNC = [[n] + [0]*4 + POLICY + POLL*(n-5) for n in (6, 7)]
ASYNC_LABELS = ['lock', 'lock', 'fingerprint', 'fingerprint', 'policy', 'probe', 'probe']


def pattern(shapes):
    """Only recognize these archived topologies, never infer from PID order."""
    check(shapes[:5] == [OPENING] + [[0]]*4 and shapes[-2:] == [[0], POLL],
          'unmatched cycle')
    labels = ['pic_parse', 'single', 'single', 'single', 'single']
    middle = shapes[5:-2]
    if middle and middle[0] in ASYNC:
        labels.append('async')
        middle = middle[1:]
    check(middle == [[0]] or middle == [[0], CACHED, CACHED], 'unmatched middle')
    labels.append('single')
    return labels + ['cached']*(len(middle)-1) + ['single', 'pic_poll']


def sums(spans, vectors, ticks):
    times = idle.residual(spans, vectors)
    covered = times['vector_ns']
    if ticks is not None:
        covered = idle.residual(spans, family.periodic.union(vectors + ticks))['vector_ns']
    return dict(current_ns=times['current_ns'], vector_ns=times['vector_ns'],
                extra_tick_ns=covered-times['vector_ns'] if ticks is not None else None,
                residual_ns=times['current_ns']-covered)


def rx_overlap(h, rows, rx, spans, numbers, irq):
    """Use exactly the 4095 64-KiB gaps, without the initial block."""
    check(rx['mode'] == 'copy' and rx['mib'] == 256, 'RX geometry')
    marks = family.periodic.edges(rx)
    proven = family.dispatch.report(h, rows, rx)
    tid = proven['inferred_tid']
    check(tid not in numbers, 'receiver in family')
    segment = [(marks[0], tid, 0, 0, ())]
    segment.extend(row for row in rows if marks[0] < row[0] < marks[-1])
    segment.append((marks[-1], tid, 0, 0, ()))
    ready = [(b, c) for a, b, c in family.events.scheduler(segment, tid)['away_wake_resume_ns'] if b < c]
    result = family.group(spans, marks, ready, irq)
    check(result['rx_ready_ns'] <= proven['all']['runnable_ns'], 'runqueue bound')
    return result


def reduce_trace(packed, rx=None):
    h, rows = family.trace.unpack(family.physical.restore(packed))
    check((h['mask'], h['mode']) == ((64, 0) if rx is None else (704, 1)), 'profile')
    root = packed['tasks'].get('thermal')
    if root is None:
        return {'role': 'unobserved'}
    check(type(root) is int and root > 0 and list(packed['tasks'].values()).count(root) == 1,
          'ambiguous root')
    start, stop = h['start'], h['end']
    spans = idle.schedule([v for v in rows if v[2] == 7])
    numbers, births, children, vec = family.tree(rows, root)
    vectors = family.periodic.union(vec)
    ticks = None if rx is None else [(v['start_ns'], v['end_ns']) for v in family.events.ticks(rows)]
    active = defaultdict(list)
    for a, b, pid in spans:
        if pid in numbers:
            key = numbers[pid]
            check(not key or births[key][1] <= a, 'birth after switch')
            active[key].append((a, b))
    check(set(active) == set(numbers.values()), 'partial membership')
    dead, wakes = {}, defaultdict(list)
    for t, pid, g, ev, args in rows:
        if g == 7 and ev == 1 and pid in numbers and args[2] == DEAD:
            key = numbers[pid]
            check(key and key not in dead and active[key][-1][1] == t, 'death or reuse')
            dead[key] = t
        if g == 7 and ev == 2 and args[0] == root:
            wakes[numbers.get(pid)].append(t)

    def arcs(keys):
        return sorted(span for k in keys for span in active[k])

    def cost(keys):
        return sums(arcs(keys), vectors, ticks)

    def window(lo, hi):
        pieces = [(max(a, lo), min(b, hi)) for a, b in all_spans if a < hi and lo < b]
        return dict(start_ns=lo-start, duration_ns=hi-lo, **sums(pieces, vectors, ticks))

    all_spans = arcs(active)
    direct = children[0]
    shape = {k: signature(children, k) for k in direct}
    openings = [i for i, k in enumerate(direct) if shape[k] == OPENING]
    check(openings and openings[0] == 0, 'unmatched left edge')
    total = cost(active)
    groups = defaultdict(list)
    groups['root'] = [0]
    cycles = []
    for pos, index in enumerate(openings):
        more = pos + 1 < len(openings)
        right = openings[pos+1] if more else len(direct)
        top = direct[index:right]
        labels = pattern([shape[k] for k in top])
        members = []
        branches = []
        for k, label in zip(top, labels, strict=True):
            ids = grouped(children, k)
            groups[label].extend(ids)
            members.extend(ids)
            branch = dict(ordinal=k, birth_ns=births[k][1]-start, shape=shape[k],
                          hypothesis=label, tasks=len(ids), open_tasks=len(set(ids)-dead.keys()),
                          **cost(ids))
            if label == 'async':
                branch['self'] = cost([k])
                branch['children'] = []
                for i, j in enumerate(children[k]):
                    observed = grouped(children, j)
                    branch['children'].append(dict(hypothesis=ASYNC_LABELS[i], tasks=len(observed),
                                                   open_tasks=len(set(observed)-dead.keys()),
                                                   **cost(observed)))
                check(branch['current_ns'] == branch['self']['current_ns'] +
                      sum(x['current_ns'] for x in branch['children']), 'async balance')
            branches.append(branch)
        lo = births[top[0]][1]
        cycle = dict(start_ns=lo-start, births=len(members), direct=len(top),
                     open_tasks=len(set(members)-dead.keys()), cohort=cost(members),
                     branches=branches, interval=None)
        if more:
            hi = births[direct[right]][1]
            poll = top[-1]
            check(lo < births[poll][1] < dead.get(poll, 0) <= hi and
                  any(births[poll][1] < t <= dead[poll] for t in wakes[poll]),
                  'unconfirmed return')
            check(not cycle['open_tasks'], 'incomplete cohort')
            cycle['interval'] = window(lo, hi)
        cycles.append(cycle)
    totals = {k: dict(tasks=len(ids), **cost(ids)) for k, ids in groups.items()}
    check(sorted(i for ids in groups.values() for i in ids) == sorted(active), 'partition')
    edges = [window(start, births[direct[0]][1]), window(start+cycles[-1]['start_ns'], stop)]
    closed = [v['interval'] for v in cycles if v['interval'] is not None]
    for key in total:
        if total[key] is not None:
            check(total[key] == sum(v[key] for v in totals.values())
                  == sum(v[key] for v in edges+closed), 'time balance')
    result = dict(role='mapped_thermal', mask=h['mask'], capture_ns=stop-start, switch_coverage_ns=spans[-1][1]-spans[0][0],
                  direct=len(direct), descendants=len(births)-1, root_wakes=sum(map(len, wakes.values())),
                  closed_intervals=len(closed), total=total, hypotheses=totals, edges=edges, cycles=cycles)
    if rx is not None:
        union = family.periodic.union(vectors + ticks)
        result['rx'] = rx_overlap(h, rows, rx, all_spans, numbers, union)
        if 'async' in groups:
            result['rx_async'] = rx_overlap(h, rows, rx, arcs(groups['async']), numbers, union)
    return result


def replay(evidence=EVIDENCE):
    datasets = []
    for name, pin in PINS.items():
        raw = (evidence/name).read_bytes()
        check(sha256(raw).hexdigest() == pin, 'archive digest')
        datasets.append(json.loads(raw))
    source, ge0, lcd = datasets
    check(source['profile'] == 'ref' and len(source['traces']) == 2, 'idle set')
    out = {f'idle{i}': reduce_trace(z) for i, z in enumerate(source['traces'])}
    turns = {'cadence': ge0['turns']['ge0-cadence-02']}
    turns.update({name: row['transfer'] for name, row in lcd['runs'].items()})
    for name, turn in turns.items():
        check(turn['complete'] and not turn['stderr'], 'incomplete transfer')
        for i, dose in enumerate(turn['doses']):
            if dose['profile'] == 'obs':
                out[f'{name}{i:02}'] = reduce_trace(dose['trace'], dose['rx'])
    return dict(schema='opt03-thermal-1',
                limitations=['historical_role_not_rebound_at_each_edge', 'exec_unobserved',
                             'scheduled_time_includes_untraced_irq_and_instrumentation',
                             'cohorts_overlap_neighbouring_intervals'],
                pins=PINS, thermal_checkpoint_sha256=SCRIPT,
                task_receipt_sha256=IDENTITY, windows=out)


if __name__ == '__main__':
    print(json.dumps(replay(), sort_keys=True, indent=2))
