# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic passive S7 and separate native FD7 witnesses, without bench IDs."""
import unittest

import fallback as f
from test_idle import ROOT, BASE, Cycle, pack


def stamp(a=210, b=410, reason='ok', mask=31, fallback=0, rc=0):
    return f.parse_line(f'SN_CYCLE start_ns={a} stop_ns={b} reason={reason} '
                        f'mask={mask} fallback={fallback} rc={rc}\n')


def sample(rows=None, *markers, startup=False):
    traces = [] if rows is None else [f.family.physical.sanitize(pack(rows), {'supervise': ROOT})]
    data = dict(profile='native', traces=traces)
    session = dict(profile='native', traces=[t['sha256'] for t in traces], cycles=list(markers),
                   startup_confirmed=startup)
    return data, session


def replay(*args, **kw):
    return f.report(*sample(*args, **kw))


class TestFallback(unittest.TestCase):
    def test_partial_coverage(self):
        r = replay(Cycle().run('native'), stamp(), stamp(20_000_000_000, 20_001_000_000,
                   'deadline', 3, 1), startup=True)
        self.assertEqual(r['session']['fraction'], 0.5)
        self.assertEqual(r['matched']['fraction'], 0)
        self.assertEqual(r['after_startup']['fraction'], 1)
        self.assertEqual(r['s7_by_status'], {'outside': 1, 'matched': 1})
        self.assertEqual(r['s7_openings'], {'startup': 1})
        self.assertEqual(r['session']['attempt_first_service'], {'unattributed': 1})
        self.assertEqual(r['cycles'][0]['s7']['timer']['status'], 'both_wait')

    def test_fallback_descendants_and_tail(self):
        rows = Cycle().run('ref', deferred=8)
        stop = next(t for t, p, _, ev, a in rows if ev == 3 and p == ROOT and a[0] != BASE)-10
        result = replay(rows, stamp(210, stop, 'service', 3, 1))
        self.assertEqual(result['matched']['fraction'], 1)
        self.assertEqual(result['matched']['attempt_first_service'], {'rtorrent': 1})
        entry = result['cycles'][0]['s7']
        self.assertEqual(entry['descendants'], 69)
        self.assertEqual(entry['unclosed_at_stop'], 1)
        self.assertEqual(entry['vector_ns'], 100)
        self.assertEqual(entry['timer']['status'], 'both_wait')
        self.assertEqual(result['traces'][0]['unassigned_forks'], 0)
        self.assertEqual(result['traces'][0]['unassigned_child_exit_wakes_ns'], [])

    def test_distinct_first_failure(self):
        markers = [stamp(i*100+10, i*100+20, 'service', mask, 1, int(i==1))
                   for i, mask in enumerate((0, 1, 3, 7, 15))]
        r = replay(None, *markers)
        self.assertEqual(r['session']['attempt_rc'], {'0': 4, '1': 1})
        self.assertEqual(r['session']['attempt_first_service']['observer'], 1)
        self.assertIsNone(r['matched']['fraction'])

    def test_timer_wake(self):
        c = Cycle()
        c.run('native')
        c.now += f.idle.DELAY
        c.event(2, BASE)
        c.switch(BASE)
        base = c.now
        r = replay(c.run('native'), stamp(), stamp(base+210, base+410, 'busy', 0))
        self.assertEqual(r['s7_openings'], {'prior_child_unverified': 1, 'timer_compatible': 1})
        self.assertEqual(r['matched']['reasons'], {'ok': 1, 'busy': 1})

    def test_missing(self):
        r = replay(Cycle().run('native'))
        self.assertEqual(r['traces'][0]['unassigned_forks'], 1)
        self.assertEqual(len(r['traces'][0]['simple_shapes_without_marker']), 1)
        self.assertIsNone(r['after_startup'])
        self.assertEqual(r['traces'][0]['unassigned_child_exit_wakes_ns'], [100])
        self.assertIsNone(r['session']['fraction'])

    def test_no_role(self):
        d, w = sample(Cycle().run('native'), stamp())
        d['traces'][0]['tasks'] = {}
        self.assertEqual(f.report(d, w)['s7_by_status'], {'missing_role': 1})

    def test_negative_without_child(self):
        for reason, mask, attempt, rc in (('shutdown', 31, 0, 0), ('lock', 0, 0, 1),
                                          ('changed', 7, 1, 1)):
            m = stamp(210, 410, reason, mask, attempt, rc)
            r = replay(Cycle().run('native'), m)
            self.assertEqual(r['matched']['records'], 1)
            self.assertEqual(r['cycles'][0]['rc'], rc)
            self.assertEqual(r['cycles'][0]['mask'], mask)
            self.assertIsNone(r['cycles'][0]['first_service'])

    def test_reject_ambiguous_evidence(self):
        for marker, why in ((stamp(210, 810), 'partial'), (stamp(310, 410), 'unverified_endpoints'),
                            (stamp(210, 510), 'fork_mismatch'),
                            (stamp(210, 410, 'service', 3, 1), 'fork_mismatch'),
                            (stamp(210, 510, 'service', 3, 1), 'child_exit_unverified')):
            r = replay(Cycle().run('native'), marker)
            self.assertEqual(r['s7_by_status'], {why: 1})
            self.assertEqual(r['session']['records'], 1)
            self.assertIsNone(r['matched']['fraction'])

    def test_input(self):
        with self.assertRaises(ValueError):
            f.parse_line('SN_CYCLE start_ns=20')
        with self.assertRaises(ValueError):
            replay(None, stamp(), stamp())
        with self.assertRaises(ValueError):
            stamp(reason='busy', fallback=1)
        with self.assertRaises(ValueError):
            stamp(mask=7)
        data, session = sample(Cycle().run('native'), stamp())
        session['traces'][0] = '0'*64
        with self.assertRaises(ValueError):
            f.report(data, session)


if __name__ == '__main__':
    unittest.main()
