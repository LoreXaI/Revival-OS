"""Numerical cross-checks, no network or new guest."""
import json
from pathlib import Path
import unittest

import flows as f

class TestFlows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(__file__).with_name('replay.json').read_text())

    def test_inverse(self):
        for starts in ([1,1,7,9],[3,6,9],[2,4,5,8,13],[]):
            for windows in ([(0,1),(1,4),(7,8)],[(2,6)],[]):
                self.assertEqual(f.ceiling(windows,starts),
                                 max(f.count(windows,starts,d) for d in range(-20,21)))
        self.assertEqual(f.count([(0,3),(3,6)],[0,2,3,6,7]),3)

    def test_negative_phase(self):
        self.assertEqual(f.matched([(1,4)],[],1,5)['peer_marks'],0)
        self.assertEqual(f.matched([(1,4)],[1,2],2,5)['n'],0)
        # Uniform peer can mark in every gap by chance.
        r=f.matched([(0,2),(4,6)],range(1,9),0,8)
        self.assertEqual([r['peer_marks'],r['unrelated_uniform'],r['marks_phase_min_max']],
                         [4,4,[4,4]])

    def test_both_ports(self):
        for side,expected in [('tx',[39,50]),('rx',[17,17])]:
            group=self.data['physical84a'][side]
            self.assertEqual([group[port]['tail']['peer_marks'] for port in ['ge0','ge1']],expected)
            for port in ['ge0','ge1']:
                a,b=group[port]['solo'],group[port]['dual']
                self.assertGreater(b['p95_ns'],a['p95_ns'])
                self.assertGreater(b['body_ns'],a['body_ns'])
            self.assertLess(group['elapsed_ns'],group['serial_ns'])
            self.assertGreaterEqual(group['drained_ns'],group['elapsed_ns'])

    def test_missing_stamps(self):
        m=self.data['mixed']
        self.assertEqual(sum(r['dispatch_observable'] for r in m),0)
        self.assertEqual(sum(r['fsync_complete'] for r in m),23)
        self.assertEqual(sum(r['write_accepted_B'] for r in m),430*65536)
        for r in self.data['ranges']:
            for name in ('first','second'):
                self.assertGreaterEqual(r[name]['shifted_max_B'],r[name]['if_same_start_B'])

    def test_timing(self):
        for rate in range(0,6):
            for n in (0,1,16,40):
                src=f.slots(second=n,wait=rate,serial=True)
                self.assertEqual(src['finish'],32+rate*7+n)
                p=f.slots(second=n,wait=rate)
                self.assertEqual(p['finish'],max(32+rate*7,32+n))
                self.assertEqual(p['secondary_in_reference_idle'],min(n,7*rate))
                self.assertEqual(p['active_slots'],32+n)
        for key,o in f.study().items():
            self.assertEqual(o['offered'],o['sent'])
            self.assertEqual(o['sent'],o['delivered'])
        with self.assertRaises(ValueError):
            f.slots(second=-1)

    def test_false_positive(self):
        d=f.study()
        for case in ('ack_delayed','rx_penalty'):
            self.assertGreater(d[case]['secondary_in_pauses'],0)
            self.assertGreater(d[case]['primary_end'],d['isolated']['primary_end'])
            self.assertGreater(d[case]['primary_max'],d['isolated']['primary_max'])
            self.assertEqual(d[case]['primary_p95'],d['isolated']['primary_p95'])
        self.assertEqual(d['serial']['finish'],d['common_stop']['finish'])

if __name__=='__main__':
    unittest.main()
