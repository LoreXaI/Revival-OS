# SPDX-License-Identifier: GPL-2.0
"""Attribute UP scheduled spans, not exclusive CPU, to S7 task creations.

Task numbers here are creation ordinals within the family. For the two
historical matching trees only, infer branches from the pinned shell.
S7.3 records the creator, not an exec name, command line or return code.
"""
from collections import defaultdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'hr-softirq-01'))
import dispatch
import events
import periodic
import physical
import trace

check = dispatch.check
REFERENCE = {
    0: [1, 70], 1: [2, 3, 4, 5, 6, 13, 23, 24, 34, 41, 68, 69],
    6: [7, 9, 10, 11, 12], 7: [8], 13: [14, 16, 17, 18, 19, 21, 22],
    14: [15], 19: [20], 24: [25, 27, 28, 29, 30, 31, 32, 33],
    25: [26], 34: [35, 37, 38, 39, 40], 35: [36],
    41: [42, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 56, 58, 59, 60, 66, 67],
    42: [43], 53: [54, 55], 56: [57], 60: [61, 62, 63, 64, 65],
}
BRANCH = {6: 'smb', 13: 'nfs', 24: 'rtorrent', 34: 'observer', 41: 'discovery'}


LABELS = (
    'supervise', 'check', 'flock -n 9', 'raid_health', 'mktemp', 'stat.proof',
    'smb.recover', 'timeout.fork', 'timeout.watchdog', 'id -u', 'mkdir -p', 'flock -n 9',
    'readlink.exe', 'nfs.recover', 'timeout.fork', 'timeout.watchdog', 'id -u', 'mkdir -p',
    'flock -n 9', 'threads', 'cat.threads', 'rpcbind.test', 'mountd.test', 'stat.proof_same',
    'rtorrent.recover', 'timeout.fork', 'timeout.watchdog', 'id -u', 'mkdir -p', 'ls.runtime',
    'awk.runtime', 'flock -n 8', 'stat.proof', 'proc_start', 'observer.recover', 'timeout.fork',
    'timeout.watchdog', 'id -u', 'mkdir -p', 'flock 8', 'worker_lock', 'discovery.refresh',
    'timeout.fork', 'timeout.watchdog', 'id -u', 'mkdir -p', 'flock -n 9', 'cat.carrier',
    'ip', 'awk.interface', 'hostname', 'printf.host', 'grep.host', 'address_hex',
    'printf.address', 'awk.address', 'current', 'cat.current', 'smb_listening', 'grep.smb',
    'https_port', 'ls.endpoint', 'awk.endpoint', 'id.web', 'printf.hex', 'awk.tcp',
    'grep.https', 'process_pid.avahi', 'cmp', 'rm.EXIT', 'sleep 15',
)


def tree(rows, root):
    seen = {0, root}
    numbers = {root: 0}
    children = defaultdict(list)
    births = [(None, None)]
    vectors = []
    opened = None
    for ns, owner, group, ev, args in rows:
        seen.add(owner)
        if group != 7:
            continue
        if ev == 3:
            child = args[0]
            check(child not in seen, 'reused task')
            if owner in numbers:
                parent = numbers[owner]
                children[parent].append(len(numbers))
                numbers[child] = len(numbers)
                births.append((parent, ns))
        if ev in (1, 2, 3):
            seen.add(args[int(ev == 1)])
        if ev == 8:
            check(opened is None, 'nested vector')
            opened = (ns, owner, args[0])
        if ev == 9:
            check(opened and opened[1:] == (owner, args[0]), 'vector mismatch')
            vectors.append((opened[0], ns))
            opened = None
    check(opened is None, 'truncated vector')
    return numbers, births, children, vectors


def group(spans, marks, ready, irq):
    """Clip to matched edges. Count each gap only once for a union of tasks."""
    spans = sorted(spans)
    overlap = lambda v: dispatch._overlap(marks, v)
    total = overlap(spans)
    covered = overlap(periodic.intersections(spans, irq))
    eligible = list(periodic.intersections(spans, ready))
    waiting = overlap(eligible)
    joint = overlap(periodic.intersections(eligible, irq))
    check(all(0 <= j <= min(c, w) <= max(c, w) <= t and c+w-j <= t
              for t, c, w, j in zip(total, covered, waiting, joint, strict=True)), 'span closure')
    slow = [i for i, (a, b) in enumerate(zip(marks, marks[1:])) if b-a > 2_000_000 and total[i]]
    return dict(current_ns=sum(total), vector_tick_ns=sum(covered),
                residual_ns=sum(total)-sum(covered), rx_ready_ns=sum(waiting),
                rx_ready_residual_ns=sum(waiting)-sum(joint), slow_gaps=len(slow),
                slow_ready_ns=sum(waiting[i] for i in slow))


def census(item):
    check(item['profile'] == 'obs', 'OBS only')
    packed = item['trace']
    root = packed['tasks']['supervise']
    h, rows = trace.unpack(physical.restore(packed))
    rx = item['rx']
    marks = periodic.edges(rx)
    proven = dispatch.report(h, rows, rx)
    tid, spans = dispatch._identity(rows, [rx['start_mono_ns'], *marks])
    check(h['mask'] == 704 and tid == proven['inferred_tid'] != root and root > 0, 'identity')
    start, end = marks[0], marks[-1]
    segment = [(start, tid, 0, 0, ())]
    segment.extend(row for row in rows if start < row[0] < end)
    segment.append((end, tid, 0, 0, ()))
    ready = [(b, c) for a, b, c in events.scheduler(segment, tid)['away_wake_resume_ns'] if c > b]
    numbers, births, children, vectors = tree(rows, root)
    check(children == REFERENCE and all(start <= t < end for _, t in births[1:]),
          'unmatched family or boundary')
    irq = periodic.union(vectors + [(v['start_ns'], v['end_ns']) for v in events.ticks(rows)])
    active = defaultdict(list)
    for a, b, pid in spans:
        if pid in numbers and a < end and b > start:
            active[numbers[pid]].append((max(a, start), min(b, end)))
    check(set(active) == set(range(len(numbers))), 'missing member')
    branches = defaultdict(list)
    members = []
    for i, (parent, birth) in enumerate(births):
        here = active[i]
        check(not birth or birth <= here[0][0], 'premature switch')
        label = BRANCH.get(i, members[parent]['branch'] if parent is not None else 'control')
        branches[label].extend(here)
        members.append(dict(id=i, creator=parent, branch=label, hypothesis=LABELS[i], runs=len(here),
                            first_ns=here[0][0]-start, last_ns=here[-1][1]-start,
                            **group(here, marks, ready, irq)))
    total = group([v for s in branches.values() for v in s], marks, ready, irq)
    parts = {k: group(v, marks, ready, irq) for k, v in branches.items()}
    for key in total:
        if key.endswith('_ns'):
            check(total[key] == sum(m[key] for m in members) == sum(v[key] for v in parts.values()),
                  'unbalanced branches')
    check(total['rx_ready_ns'] <= proven['all']['runnable_ns'], 'runqueue bound')
    return dict(total=total, branches=parts, members=members)
