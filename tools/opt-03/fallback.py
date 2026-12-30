# SPDX-License-Identifier: GPL-3.0-or-later
"""Native supervision. Keep FD7 session evidence separate from sampled S7.

python3 -B tools/opt-03/fallback.py idle.json --session session.json

idle.json is the anonymized native input for idle_report. Session format:
{"profile":"native","traces":["<sanitized sha256>", ...],
 "cycles":[{"start_ns":210,"stop_ns":410,"reason":"ok","mask":31,
            "fallback":0,"rc":0}], "startup_confirmed":false}
Use parse_line on complete SN_CYCLE records, never synthesize missing rows.
The keeper must attest worker identity, one continuous session, clock domain
and the first marker's provenance before setting startup_confirmed. Both
arrays may be empty. Missing a marker cannot establish success or failure.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import idle
from idle import check, family
from idle_report import marker_list, unique


LINE = re.compile(r'SN_CYCLE start_ns=([0-9]+) stop_ns=([0-9]+) reason=([a-z_]+) '
                  r'mask=([0-9]+) fallback=([01]) rc=([01])\n?')
SERVICE = {0: 'smb', 1: 'nfs', 3: 'rtorrent', 7: 'observer', 15: 'discovery'}


def validate(cycles):
    # Reuse the versioned six-field schema and strict monotonic ordering.
    marker_list(dict(sha256=None, cycles=cycles), dict(sha256=None))
    for m in cycles:
        reason = m['reason']
        if reason == 'ok':
            check((m['mask'], m['fallback'], m['rc']) == (31, 0, 0), 'invalid success')
        expected = int(reason not in ('ok', 'busy', 'lock', 'shutdown'))
        check(m['fallback'] == expected, 'reason/attempt mismatch')
        if not expected:
            check(m['rc'] == int(reason == 'lock'), 'invalid denial status')


def parse_line(line):
    if isinstance(line, bytes):
        line = line.decode('ascii')
    match = LINE.fullmatch(line)
    check(match, 'SN_CYCLE syntax')
    a, b, why, mask, attempt, rc = match.groups()
    marker = dict(start_ns=int(a), stop_ns=int(b), reason=why, mask=int(mask),
                  fallback=int(attempt), rc=int(rc))
    validate([marker])
    return marker


def counts(items):
    tried = [m for m in items if m['fallback']]
    return dict(records=len(items), attempts=len(tried),
                fraction=len(tried)/len(items) if items else None,
                reasons=dict(Counter(m['reason'] for m in items)),
                rc=dict(Counter(str(m['rc']) for m in items)),
                attempt_rc=dict(Counter(str(m['rc']) for m in tried)),
                attempt_reasons=dict(Counter(m['reason'] for m in tried)),
                attempt_first_service=dict(Counter(m['first_service'] or 'unattributed'
                                                   for m in tried)))


class Window:
    """One trace only. Never carry IDs or infer switches across gaps."""
    def __init__(self, trace):
        blob = family.physical.restore(trace)
        self.header, rows = family.trace.unpack(blob)
        check(self.header['mask'] == 64 and self.header['mode'] == 0, 'not passive S7')
        tasks = trace['tasks']
        check(all(type(n) is int and n > 0 for n in tasks.values())
              and len(set(tasks.values())) == len(tasks), 'ambiguous role')
        self.root = tasks.get('supervise')
        self.spans = idle.schedule(rows)
        self.runs = [(a, b) for a, b, p in self.spans if p == self.root]
        self.birth = {a[0]: (t, p) for t, p, _, e, a in rows if e == 3}
        self.direct = [(t, child) for child, (t, p) in self.birth.items() if p == self.root]
        self.wakes = [(t, p) for t, p, _, e, a in rows if e == 2 and a[0] == self.root]
        self.stops = [(t, p, a[2], a[3]) for t, p, _, e, a in rows if e == 1]
        self.dead = {p: t for t, p, state, _ in self.stops if state == idle.DEAD}
        self.vectors = family.tree(rows, self.root or 0)[3] if self.root else []
        self.roles = {}
        # Independent check for a visible wake -> sleep cycle with no FD7.
        # This shape is never itself counted as a positive outcome.
        self.simple = idle.quiet(blob, self.root, 'native') if self.root else []
        self.used = set()
        self.openings = set()

    def opening(self, marker):
        """A child returning from a slow check may also wake its parent."""
        t = marker['start_ns']
        if marker['startup']:
            return dict(kind='startup', start_ns=None)
        for when, source in reversed(self.wakes):
            if when >= t:
                continue
            start = next((a for a, _ in self.runs if when < a <= t), None)
            if (start is None or not when < self.dead.get(source, 0) <= start or
                    any(p == self.root and when < x < t and state and not preempt
                        for x, p, state, preempt in self.stops)):
                break
            kind = 'prior_child_unverified'
            if source in self.birth:
                at, parent = self.birth[source]
                if (parent == self.root and when-at >= idle.DELAY and
                        not any(p == source for _, p in self.birth.values()) and
                        self.wait(source, at, when) is not None):
                    kind = 'timer_compatible'
            self.openings.add(when)
            return dict(kind=kind, wake_ns=when, start_ns=start)
        return dict(kind='unobserved', start_ns=None)

    def wait(self, who, after, before):
        first = next(((t, state) for t, p, state, preempt in self.stops
                      if p == who and after < t < before and state and not preempt), None)
        return first[0] if first and first[1] == idle.WAIT else None

    def timer(self, stop, bound):
        """Only attribute a following sleep setup with both waits visible."""
        item = next(((t, p) for t, p in self.direct if stop < t < bound), None)
        if item is None:
            return dict(status='absent_or_truncated')
        at, child = item
        a, b = self.wait(self.root, at, bound), self.wait(child, at, bound)
        if (not a or not b or any(parent == child for _, parent in self.birth.values())
                or self.dead.get(child, at+idle.DELAY) < at+idle.DELAY
                or any(at < t <= max(a, b) for t, _ in self.direct)):
            return dict(status='unconfirmed')
        self.roles[child] = 'sleep_setup'
        return dict(status='both_wait', birth_ns=at, end_ns=max(a, b))

    def account(self, marker, bound):
        start, stop = marker['start_ns'], marker['stop_ns']
        if not self.root:
            return dict(status='missing_role')
        if not all(any(a <= t < b for a, b in self.runs) and
                   not any(a <= t < b for a, b in self.vectors) for t in (start, stop)):
            return dict(status='unverified_endpoints')
        forks = [(t, p) for t, p in self.direct if start <= t <= stop]
        # rc=1 includes a possible failed fork. No successful fallback without a child.
        if (len(forks) > marker['fallback'] or
                (marker['fallback'] and not forks and not marker['rc'])):
            return dict(status='fork_mismatch')
        if forks and not forks[0][0] < self.dead.get(forks[0][1], 0) < stop:
            return dict(status='child_exit_unverified')
        group = {self.root}
        for child, (t, parent) in self.birth.items():
            if start <= t <= stop and parent in group:
                group.add(child)
        if forks:
            self.roles[forks[0][1]] = 'fallback'
        arcs = [(max(a, start), min(b, stop)) for a, b, p in self.spans
                if p in group and a < stop and b > start]
        self.used.add((start, stop))
        return dict(status='matched', opening=self.opening(marker),
                    direct_forks=len(forks), descendants=len(group)-1,
                    unclosed_at_stop=sum(self.dead.get(p, stop+1) > stop for p in group-{self.root}),
                    timer=self.timer(stop, bound) if not marker['rc'] else dict(status='rc_failure'),
                    **idle.residual(arcs, self.vectors))

    def audit(self, markers):
        # Include every creation by the worker, even for markerless or cut cycles.
        # Neither an unidentified fork nor a wake alone proves a missing cycle.
        unattributed = [when for when, source in self.wakes
                        if when not in self.openings and when < self.dead.get(source, 0)
                        and not any(a <= when <= b for a, b in self.used)]
        gaps = [dict(start_ns=c['start_ns'], end_ns=c['end_ns']) for c in self.simple
                if not any(m['start_ns'] < c['end_ns'] and c['start_ns'] < m['stop_ns']
                           for m in markers)]
        return dict(simple_shapes_without_marker=gaps, start_ns=self.header['start'], end_ns=self.header['end'],
                    matched=len(self.used), role_present=self.root is not None,
                    unassigned_child_exit_wakes_ns=unattributed,
                    unassigned_forks=sum(p not in self.roles for _, p in self.direct),
                    wakeups_ns=[t for t, _ in self.wakes],
                    births=[dict(at_ns=t, role=self.roles.get(p, 'unassigned'))
                            for t, p in self.direct])


def report(data, session):
    check(data['profile'] == session['profile'] == 'native', 'profile')
    pins = [t['sha256'] for t in data['traces']]
    check(pins == session['traces'] and len(pins) == len(set(pins)), 'trace order/digest')
    start = session['startup_confirmed']
    markers = session['cycles']
    validate(markers)
    check(type(start) is bool and (not start or markers), 'startup')
    windows = [Window(t) for t in data['traces']]
    check(all(a.header['end'] < b.header['start'] for a, b in zip(windows, windows[1:])),
          'overlapping traces')
    ledger = []
    for i, marker in enumerate(markers):
        a, b = marker['start_ns'], marker['stop_ns']
        entry = dict(**marker, ordinal=i, startup=start and i == 0, elapsed_ns=b-a,
                     first_service=SERVICE.get(marker['mask']) if marker['reason'] == 'service' else None,
                     s7=dict(status='outside'))
        for j, window in enumerate(windows):
            lo, hi = window.header['start'], window.header['end']
            if lo <= a and b <= hi:
                bound = min(hi, markers[i+1]['start_ns']) if i+1 < len(markers) else hi
                entry['s7'] = dict(trace=j, **window.account(entry, bound))
                break
            if a <= hi and b >= lo:
                entry['s7'] = dict(status='partial')
        ledger.append(entry)
    matched = [m for m in ledger if m['s7']['status'] == 'matched']
    return dict(profile='native', session=counts(ledger), matched=counts(matched),
                after_startup=counts(ledger[1:]) if start else None,
                matched_by_opening={
                    kind: counts([m for m in matched if m['s7']['opening']['kind'] == kind])
                    for kind in sorted({m['s7']['opening']['kind'] for m in matched})},
                startup=counts([m for m in ledger if m['startup']]),
                s7_by_status=dict(Counter(m['s7']['status'] for m in ledger)),
                s7_openings=dict(Counter(m['s7']['opening']['kind'] for m in matched)),
                traces=[dict(sha256=p, **w.audit(markers)) for p, w in zip(pins, windows)],
                cycles=ledger, limits=[
                    'Rates use observed FD7 records. Missing evidence is not a negative result.',
                    'Fallback counts attempts, rc is the cycle result, not a recovery verdict.',
                    'Service is the first rejected path, not a diagnosis. Other masks are partial.',
                    'Simple markerless shapes are hints only. Unassigned forks may include fallback.',
                    'S7 matches the marker interval, not necessarily the timer or delayed exits.',
                    'Residual includes hard IRQ and probe cost. No lock duration inferred.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--session', required=True, type=Path)
    args = parser.parse_args()
    def load(path):
        return json.loads(path.read_bytes(), object_pairs_hook=unique)

    print(json.dumps(report(load(args.source), load(args.session)), indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
