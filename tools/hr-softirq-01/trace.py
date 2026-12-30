# SPDX-License-Identifier: GPL-2.0
"""Offline ABI-2 trace validation. Transport and bench eligibility are separate.

No interpolation between passes, clock domains or CPUs. All times are elapsed
ns, with IRQ and probe overhead. A counterfactual is local to a checkpoint.
Only the first divergence in each observed cycle has a shared preceding path.
"""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

import distribution
import events
import reclaim

LIMIT = 2_000_000
U32 = (1 << 32)-1
HEADER = struct.Struct('<8I4Q')
RECORD = struct.Struct('<QIHH12I')
stats = distribution._stats


def require(condition, label):
    if not condition:
        raise ValueError(label)


def unpack(blob):
    require(64 <= len(blob) <= 4194304, 'trace size')
    fields = 'magic abi mask mode capacity count lost reason start deadline end generation'
    h = dict(zip(fields.split(), HEADER.unpack_from(blob), strict=True))
    require((h['magic'], h['abi']) == (0x31305950, 2), 'ABI')
    mask, mode = h['mask'], h['mode']
    require(mode <= 2 and not mask & ~963 and
            (mode == 2 or bool(mode) == bool(mask & 512)), 'profile')
    require(0 < h['capacity'] <= 65535 and h['count'] <= h['capacity']
            and len(blob) == (1+h['count'])*64, 'length')
    require(mask or (h['capacity'], mode, h['count']) == (1, 2, 0), 'HR only')
    require(not h['lost'] and h['reason'] == 1, 'incomplete')
    ms, rem = divmod(h['deadline']-h['start'], 1000000)
    require(not rem and 1 <= ms <= 30000 and h['generation']
            and h['start'] <= h['end'] < h['deadline'], 'clock bounds')
    prev = h['start']
    rows = []
    for ns, pid, group, event, *args in RECORD.iter_unpack(blob[64:]):
        require(prev <= ns <= h['end'], 'stamp')
        prev = ns
        checkpoint = group == 7 and event in (10, 11)
        require(1 <= group <= 9 and mask & (512 if checkpoint else 1 << (group-1)), 'group')
        if not checkpoint:
            events.decode(group, event, args)
        rows.append((ns, pid, group, event, args))
    return h, rows


def decisions(h, rows):
    """S7.10/11 with exact restart, vector and wake-attempt accounting."""
    require(h['mask'] & 512, 'no checkpoint probe')
    points = []
    wake = again = None
    vectors = []
    active = None
    diverged = False
    for ns, pid, g, e, a in rows:
        if g == 7 and e == 8:
            require(active is None and not wake, 'open vector')
            active = (pid, ns, a[0])
        elif g == 7 and e == 9:
            require(active and (active[0], active[2]) == (pid, a[0]), 'vector exit')
            vectors.append((*active, ns))
            active = None
        if (g, e) == (7, 11):
            require(wake and wake['pid'] == pid and wake['pending'] == a[2]
                    and not any(a[3:]) and ((a[0] == 0 and a[1] == U32) or
                    (a[0] and a[1] in (0, 1))), 'wake result')
            wake.update(wake_ns=ns, daemon_pid=a[0], woke=a[1])
            wake = None
        if (g, e) != (7, 10):
            continue
        lo, hi, tlo, thi, end, j, served, pending, left, flags, index, mode = a
        start, stamp = lo | hi << 32, tlo | thi << 32
        require(not wake and h['start'] <= start <= stamp <= ns and mode == h['mode']
                and 1 <= left <= 10 and index == 11-left and 0 < served < 1024
                and pending < 1024, 'checkpoint')
        if h['mask'] & 64:
            require(not active and all(owner == pid and start <= t <= end_ns <= stamp
                                       for owner, t, _, end_ns in vectors)
                    and [v for _, _, v, _ in vectors] == [i for i in range(10) if served >> i & 1],
                    'vector mismatch')
            vectors.clear()
        if again:
            require((pid, start, end, served, index) == (again['pid'], again['start_ns'],
                    again['end_jiffy'], again['pending'], again['index']+1)
                    and not (again['flags'] ^ flags) & 32
                    and again['record_ns'] <= stamp, 'restart continuity')
        else:
            require(index == 1 and (not points or start >= points[-1]['record_ns']), 'cycle')
            diverged = False
        # A cycle starts one jiffy before 'end' on this HZ100 build.
        prior = again['jiffy'] if again else (end-1) & U32
        require(((j-prior) & U32) < 1 << 31, 'jiffy regression')
        if points and not again:
            require(((prior-points[-1]['jiffy']) & U32) < 1 << 31, 'start jiffy regression')
        elapsed = stamp-start
        expired = ((j-end) & U32) < (1 << 31)
        gate = bool(pending and left > 1 and not flags & 4)
        ref, hr = gate and not expired, gate and elapsed < LIMIT
        actual = hr if mode == 2 else ref
        # A complete, lossless pre-expiry capture cannot contain fallback.
        expected = (expired | ((elapsed >= LIMIT) << 1) | (flags & 36) |
                    ((left == 1) << 3) | ((not pending) << 4) |
                    ((mode == 2) << 6) | (ref << 7) | (hr << 8) | (actual << 9))
        require(flags == expected, 'reason flags')
        d = dict(pid=pid, start_ns=start, at_ns=stamp, record_ns=ns, elapsed_ns=elapsed,
                 first_change=not diverged and ref != hr,
                 end_jiffy=end, jiffy=j, served=served, pending=pending, index=index,
                 flags=flags, ref=ref, hr=hr, actual=actual, changed=ref != hr)
        points.append(d)
        diverged |= ref != hr
        again = d if actual else None
        wake = d if not actual and pending else None
    require(not wake and not again and not vectors and not active, 'open pass')
    return points


def next_vectors(wake, rows, daemon):
    """First later entry of each pending vector, regardless of context.

    The vector is a coalescing bit, not an identifier of individual work.
    Never infer a packet latency or that the wake caused that execution.
    """
    entries = {}
    for ns, pid, g, e, a in rows:
        if (g, e) == (7, 8):
            entries.setdefault(a[0], []).append((ns, pid))
    result = {}
    for vector in range(10):
        requests = [p for p in wake if p['pending'] >> vector & 1]
        if not requests:
            continue
        times = entries.get(vector, [])
        elapsed = []
        on_daemon = 0
        for p in requests:
            i = bisect_left(times, (p['wake_ns'],))
            if i < len(times):
                t, pid = times[i]
                elapsed.append(t-p['wake_ns'])
                on_daemon += pid in daemon
        result[vector] = dict(delay_ns=stats(elapsed), unmatched=len(requests)-len(elapsed),
                              daemon_context=on_daemon, other_context=len(elapsed)-on_daemon)
    return result


def summarize(points, rows):
    first = [p for p in points if p['index'] == 1]
    exits = [p for p in points if not p['actual']]
    over = [p['elapsed_ns']-LIMIT for p in first if p['elapsed_ns'] > LIMIT]
    cycles = Counter()
    changes = {}
    for p in points:
        if p['index'] == 1:
            key = len(cycles)
        cycles[key] += bool(p['served'] & 8)
        if p['changed']:
            changes.setdefault(key, p)
    wake = [p for p in exits if p['pending']]
    daemon = {p['pid'] for p in points if p['flags'] & 32}
    daemon.update(p['daemon_pid'] for p in wake if p['daemon_pid'])
    require(len(daemon) <= 1, 'ksoftirqd identity')
    switches = [ns for ns, _, g, e, a in rows if (g, e) == (7, 1) and a[1] in daemon]
    entered = [p['start_ns'] for p in first if p['flags'] & 32]
    def wait(stamps):
        out = []
        for p in wake:
            i = bisect_left(stamps, p['wake_ns'])
            if i < len(stamps):
                out.append(stamps[i]-p['wake_ns'])
        return dict(unmatched=len(wake)-len(out), **stats(out))
    return dict(passes=len(points), cycles=len(first), passes_pending=sum(bool(p['pending']) for p in points),
                gate_eligible=sum(bool(p['pending'] and not p['flags'] & 12) for p in points),
                restart=sum(p['actual'] for p in points),
                would_change=sum(p['changed'] for p in points), divergent_cycles=len(changes),
                first_hr_continues=sum(p['hr'] for p in changes.values()),
                first_hr_stops=sum(p['ref'] for p in changes.values()),
                reasons_exact=dict(Counter(p['flags'] for p in points)),
                checkpoint_to_record_ns=stats(p['record_ns']-p['at_ns'] for p in points),
                final_reasons_mask31=dict(Counter(p['flags'] & 31 for p in exits)),
                net_rx_actions_per_cycle=dict(Counter(cycles.values())),
                cycle_to_last_check_ns=stats(p['elapsed_ns'] for p in exits),
                first_checkpoint_ns=stats(p['elapsed_ns'] for p in first),
                first_excess_ns=stats(over),
                first_excess_pending=sum(p['elapsed_ns'] > LIMIT and bool(p['pending']) for p in first),
                wake_returns=dict(Counter(p['woke'] for p in wake)), daemon_cycles=len(entered),
                next_vector=next_vectors(wake, rows, daemon),
                next_daemon_switch_ns=wait(switches), next_daemon_cycle_ns=wait(entered))


def gaps(h, rows, points, record):
    """Match 64 KiB intervals in a validated RX84 run to the same NAS clock.

    The first 64 KiB include startup. Event membership is [start,end).
    A coincident event anywhere inside a long gap is not proof of cause.
    """
    base = record['start_mono_ns']
    values = record['gaps_ns']
    total = record['elapsed_ns']
    require(all(type(x) is int and x > 0 for x in (base, total, record['mib'], *values))
            and len(values) == 16*record['mib']-1 and 0 < record['first_ns'] <= total-sum(values)
            and h['start'] <= base < base+total <= h['end'], 'RX84 coverage')
    starts = [base+total-sum(values)]
    for value in values:
        starts.append(starts[-1]+value)
    tick = events.ticks(rows)
    bounds = [t['start_ns'] for t in tick], [t['end_ns'] for t in tick]
    checkpoints = [p['at_ns'] for p in points]
    out = {}
    for key, group in [('all', range(len(values))),
                       ('over2ms', [i for i, t in enumerate(values) if t > LIMIT])]:
        v = [values[i] for i in group]
        item = dict(duration_ns=stats(v), excess_ns=sum(max(0, t-LIMIT) for t in v))
        if h['mask'] & 128:
            for label, offset in [('start', 0), ('end', 1)]:
                item[label+'_phase'] = distribution._phase([starts[i+offset] for i in group], bounds)
        if h['mask'] & 512:
            per_gap = [points[bisect_left(checkpoints, starts[i]):
                              bisect_left(checkpoints, starts[i+1])] for i in group]
            for label, test in [('divergence', lambda p: p['changed']),
                                ('first_divergence', lambda p: p['first_change']),
                                ('yield_pending', lambda p: p['pending'] and not p['actual']),
                                ('need_resched', lambda p: p['flags'] & 4),
                                ('daemon', lambda p: p['flags'] & 32)]:
                item[label] = sum(any(map(test, chunk)) for chunk in per_gap)
        out[key] = item
    if h['mask'] & 512:
        # Fixed adjacent windows relative to the onset of a long gap.
        # Exclude startup. Overlaps across different gaps are possible.
        pairs = []
        for i, t in enumerate(values):
            if t > LIMIT and starts[i]-LIMIT >= starts[0]:
                left = bisect_right(starts, starts[i]-LIMIT)-1
                if all(x <= LIMIT for x in values[left:i]):
                    pairs.append(starts[i])
        def hits(a, b):
            return sum(any(p['first_change'] for p in
                           points[bisect_left(checkpoints, s+a):bisect_left(checkpoints, s+b)])
                       for s in pairs)
        out['matched_2ms'] = dict(n=len(pairs), before=hits(-LIMIT, 0), inside=hits(0, LIMIT))
    return out


def report(blob, rx84=None, tid=None):
    h, rows = unpack(blob)
    out = dict(header=h, sha256=hashlib.sha256(blob).hexdigest(),
               observed=distribution.report(rows), rx_errors=[])
    for ns, _, g, e, a in rows:
        if g == 2:
            out['rx_errors'].append(dict(ns=ns, **events.decode(g, e, a)))
    if h['mask'] & 257 == 257:
        out['reclaim'] = reclaim.report(rows)
    if not h['mask'] & 2:
        out['rx_errors'] = None
    points = []
    if h['mask'] & 512:
        points = decisions(h, rows)
        out['checkpoints'] = summarize(points, rows)
    if rx84 is not None:
        out['gaps'] = gaps(h, rows, points, rx84)
    if tid is not None:
        require(h['mask'] & 64 and tid > 0, 'no scheduler')
        indices = [i for i, r in enumerate(rows) if r[1] == tid]
        require(len(indices) > 1, 'receiver context not bracketed')
        last = indices[-1]
        if rows[last][2:4] == (7, 1):
            last -= 1
        segment = rows[indices[0]:last+1]
        require(len(segment) > 1, 'short receiver context')
        out['receiver'] = dict(first_ns=segment[0][0], last_ns=segment[-1][0],
                               **events.scheduler(segment, tid))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--rx84', type=Path, help='validated phase record for this same transfer')
    parser.add_argument('--tid', type=int, help='externally bound receiver PID')
    parser.add_argument('--infer-current', action='store_true',
                        help='require agreement of all RX84 clocks with the UP S7 timeline')
    a = parser.parse_args()
    if a.infer_current and not a.rx84:
        parser.error('--infer-current requires --rx84')
    blob = a.capture.read_bytes()
    record = json.loads(a.rx84.read_text()) if a.rx84 else None
    result = report(blob, record, a.tid)
    if a.infer_current:
        import dispatch
        derived = dispatch.report(*unpack(blob), record)
        require(a.tid is None or a.tid == derived['inferred_tid'], 'receiver identity disagreement')
        result['dispatch'] = derived
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
