# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic S7 activations plus independent accounting on the public replay."""
import json
from pathlib import Path
import unittest

import idle
from idle import family, fixture

PUBLIC = Path(__file__).resolve().parents[2] / 'wiki/docs/testing/evidence/opt-03/idle-v1/idle.json'
tr = family.trace
# Local synthetic roles, unrelated to the identifiers in the published traces.
ROOT, PREVIOUS, OTHER = range(1, 4)
BASE = OTHER + 1


def pack(rows, *, lost=0, mode=0):
    header = tr.HEADER.pack(0x31305950, 2, 64, mode, 65535, len(rows), lost, 1,
                            0, 30_000_000_000, rows[-1][0], 1)
    return header + b''.join(tr.RECORD.pack(t, p, g, e, *a, *([0] * (12-len(a))))
                            for t, p, g, e, a in rows)


class Cycle:
    """Generate an ordered tree. One event step lasts 100 ns by convention."""
    def __init__(self):
        self.rows = []
        self.now = 0
        self.owner = PREVIOUS
        self.next = BASE

    def event(self, event, *args):
        self.now += 100
        self.rows.append((self.now, self.owner, 7, event, args))

    def switch(self, target, state=0, preempt=0):
        self.event(1, self.owner, target, state, preempt)
        self.owner = target

    def run(self, profile='ref', *, deferred=None, preempt=False):
        self.event(2, ROOT)
        self.switch(ROOT, idle.DEAD)
        children = {0: [1]} if profile == 'native' else fixture.shape(profile)
        last = children[0][-1]
        late = []

        def spawn(order):
            task, creator = self.next, self.owner
            self.next += 1
            self.event(3, task)
            self.switch(task, idle.WAIT)
            for child in children.get(order, []):
                spawn(child)
            if order == last:
                if preempt:
                    self.switch(OTHER, 0, 1)
                    self.switch(task)
                self.switch(0, idle.WAIT)
            elif order == deferred:
                self.switch(creator, idle.WAIT)
                late.append(task)
            else:
                self.event(2, creator)
                self.switch(creator, idle.DEAD)

        self.event(8, 3)
        self.event(9, 3)
        for child in children[0]:
            spawn(child)
        self.switch(OTHER)
        for task in late:
            self.event(2, task)
            self.switch(task)
            self.event(8, 3)
            self.event(9, 3)
            self.switch(OTHER, idle.DEAD)
        return self.rows


class Quiet(unittest.TestCase):
    def test_orders(self):
        for profile in fixture.PROFILES:
            with self.subTest(profile=profile):
                rows = Cycle().run(profile)
                result, = idle.quiet(pack(rows), ROOT, profile)
                self.assertEqual(len(result['members']), len(fixture.expected(profile)))
                self.assertEqual(result['vector_ns'], 100)
                self.assertEqual(result['tail']['residual_ns'], 0)
                self.assertEqual(result['residual_ns'], result['with_tail_residual_ns'])
                self.assertEqual(result['current_ns'], result['elapsed_ns'])
                self.assertEqual(idle.quiet(pack(rows), ROOT, 'native'), [])

    def test_native(self):
        cycle = Cycle()
        cycle.run('native', preempt=True)
        cycle.now += 15_000_000_000
        cycle.event(2, BASE)
        cycle.switch(BASE)
        cycle.run('native')
        first, second = idle.quiet(pack(cycle.rows), ROOT, 'native')
        self.assertEqual(first['elapsed_ns'] - first['current_ns'], 100)
        self.assertEqual(first['current_ns'] - second['current_ns'], 100)
        self.assertEqual(first['branches']['control']['children'], 1)
        self.assertEqual(first['members'][1]['hypothesis'], 'sleep 15')
        self.assertEqual(second['with_tail_residual_ns'], second['residual_ns'])
        self.assertLess(first['end_ns'], second['start_ns'])

    def test_short_child_is_not_a_sleep(self):
        cycle = Cycle()
        cycle.run('native')
        cycle.now += 1_000_000_000
        cycle.event(2, BASE)
        cycle.switch(BASE)
        cycle.run('native')
        self.assertFalse(idle.quiet(pack(cycle.rows), ROOT, 'native'))

    def test_no_wake_or_unfinished_sleep(self):
        rows = Cycle().run('native', preempt=True)
        self.assertFalse(idle.quiet(pack(rows[1:]), ROOT, 'native'))
        self.assertFalse(idle.quiet(pack(rows[:-2]), ROOT, 'native'))
        self.assertFalse(idle.quiet(pack(rows[:-1]), ROOT, 'native'))
        t, p, g, e, a = rows[-2]
        rows[-2] = t, p, g, e, (*a[:2], 0, 1)
        self.assertFalse(idle.quiet(pack(rows), ROOT, 'native'))

    def test_stale_wake(self):
        cycle = Cycle()
        cycle.event(2, ROOT)
        cycle.switch(ROOT, idle.DEAD)
        cycle.switch(BASE + 1, idle.WAIT)
        rows = cycle.run('native')
        del rows[3]   # missing the second activation
        self.assertFalse(idle.quiet(pack(rows), ROOT, 'native'))

    def test_partial_ref(self):
        rows = Cycle().run()
        self.assertFalse(idle.quiet(pack(rows[1:]), ROOT, 'ref'))
        self.assertFalse(idle.quiet(pack(rows[:-4]), ROOT, 'ref'))
        self.assertFalse(idle.quiet(pack(rows), ROOT, 'recover'))
        self.assertFalse(idle.quiet(pack(rows), OTHER, 'ref'))

    def test_tail(self):
        rows = Cycle().run(deferred=8)
        result, = idle.quiet(pack(rows), ROOT, 'ref')
        tail = result['tail']
        self.assertTrue(tail['complete'])
        self.assertEqual([x['id'] for x in tail['members']], [8])
        self.assertEqual((tail['current_ns'], tail['vector_ns'], tail['residual_ns']), (300, 100, 200))
        self.assertEqual(result['residual_ns'] + 200, result['with_tail_residual_ns'])
        # Valid capture ending before the watchdog's final switch.
        partial, = idle.quiet(pack(rows[:-1]), ROOT, 'ref')
        self.assertEqual(partial['residual_ns'], result['residual_ns'])
        self.assertFalse(partial['tail']['complete'])
        self.assertEqual(partial['tail']['missing'], [8])
        self.assertIsNone(partial['tail']['current_ns'])
        self.assertIsNone(partial['with_tail_residual_ns'])

    def test_trace_faults(self):
        rows = Cycle().run('native')
        t, p, g, e, a = rows[2]
        wrong_owner = [*rows[:2], (t, OTHER, g, e, a), *rows[3:]]
        for damaged in [pack(rows)[:-1], pack(rows, lost=1), pack(rows, mode=2),
                        pack(wrong_owner), pack(rows[:3]), pack(rows[:3] + rows[4:])]:
            with self.assertRaises(ValueError):
                idle.quiet(damaged, ROOT, 'native')

    def test_vectors(self):
        self.assertEqual(idle.residual([(2, 4), (5, 9)], [(1, 3), (6, 8)]),
                         dict(current_ns=6, vector_ns=3, residual_ns=3))
        with self.assertRaises(ValueError):
            idle.schedule([(1, ROOT, 7, 8, (3,)), (2, ROOT, 7, 1, (ROOT, OTHER, 0, 0)),
                           (3, OTHER, 7, 1, (OTHER, ROOT, 0, 0)), (4, ROOT, 7, 9, (3,)),
                           (5, ROOT, 7, 1, (ROOT, OTHER, 0, 0))])

    def test_cadence(self):
        rows = [(t * 10**6, OTHER, 7, 2, (ROOT,)) for t in (0, 308, 620, 933)]
        self.assertEqual(idle.wakes(pack(rows), ROOT)['near_310'], 2)
        with self.assertRaises(ValueError):
            idle.wakes(pack(rows, mode=2), ROOT)

    def test_published(self):
        data = json.loads(PUBLIC.read_bytes())
        self.assertEqual(data['profile'], 'ref')
        self.assertEqual(len(data['traces']), 2)
        for packed in data['traces']:
            blob = family.physical.restore(packed)
            root = packed['tasks']['supervise']
            group, = idle.quiet(blob, root, 'ref')
            self.assertTrue(group['tail']['complete'])
            self.assertFalse(idle.quiet(blob, root, 'native'))
            self.assertEqual(len(group['members']), len(family.LABELS))
            self.assertEqual([m['id'] for m in group['tail']['members']],
                             [i for i, label in enumerate(family.LABELS) if label == 'timeout.watchdog'])
            # Independently integrate between adjacent records by owner.
            # Both public traces have precisely one complete family.
            _, rows = tr.unpack(blob)
            seen = {root}
            current = vector = 0
            active = False
            for row, following in zip(rows, rows[1:]):
                t, p, _, ev, a = row
                if ev == 3 and p in seen:
                    seen.add(a[0])
                if ev in (8, 9):
                    active = ev == 8
                if following[1] in seen:
                    duration = following[0] - t
                    current += duration
                    if active:
                        vector += duration
            tail = group['tail']
            self.assertEqual(current, group['current_ns'] + tail['current_ns'])
            self.assertEqual(vector, group['vector_ns'] + tail['vector_ns'])
            self.assertEqual(current-vector, group['with_tail_residual_ns'])
            for key in ('current_ns', 'vector_ns', 'residual_ns'):
                self.assertEqual(group[key], sum(r[key] for r in group['branches'].values()))
                self.assertEqual(tail[key], sum(r[key] for r in tail['members']))


if __name__ == '__main__':
    unittest.main()
