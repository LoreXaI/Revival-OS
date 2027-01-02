# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from align01.network import report


class Network(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        results = report()
        cls.archive = results['archive']
        cls.model = results['synthetic']

    def test_archives_keep_scope(self):
        self.assertFalse(self.archive['fit_allowed'])
        physical = self.archive['physical']
        self.assertEqual([x[1] for x in physical['bdi']], [2112, 1056, 1056, 2112])
        self.assertEqual([x[2] == 0 for x in physical['bdi']], [False, False, True, True])
        self.assertEqual({x[2] for x in physical['diag']}, {2113})
        self.assertEqual([x[0] for x in physical['hr']], ['ref', 'hr', 'hr', 'ref'])
        self.assertGreater(physical['sim07c_read47_margin_B'], 0)
        guest = self.archive['guest_MEM04']
        self.assertGreater(guest['2048']['tail_ms'], guest['auto']['tail_ms'])

    def test_ack_and_phase(self):
        rows = {tuple(r[:4]):r[4:] for r in self.model['transport']['rows']}
        self.assertEqual(len(rows), 36)
        fast = rows[256, -64, 200, 1024]
        self.assertGreater(fast[0], rows[256, 0, 200, 1024][0])
        self.assertEqual(fast[:3], rows[256, -64, 200, 128][:3])
        self.assertGreater(rows[256, -64, 200, 128][3], fast[3])
        self.assertLess(rows[256, -64, 2000, 128][0], fast[0])
        for cell, ack, low, middle, high, ref in self.model['cells']['rows']:
            self.assertEqual([low, middle, high, ref], sorted((low, middle, high, ref)))
            if ack == 2000:
                self.assertEqual(middle, ref)
                self.assertLess(low, ref)

    def test_scheduling_is_a_bound(self):
        rows = self.model['cpu']['rows']
        self.assertEqual(len(rows), 18)
        for tier, stride, rpc, phase, offer, tx, rx, spare, steps, limit in rows:
            self.assertLessEqual(limit, offer)
            self.assertAlmostEqual(tx*offer + rx*spare, 1e6, delta=12)
            self.assertEqual(steps, sum(x > spare for x in self.model['cpu']['GE1_RX_MiB_s_per_step']))
            if tier == 'base' and phase == -64:
                self.assertEqual(steps, int(stride == 2))

    def test_interrupt_tradeoff(self):
        replay = self.model['tx_reclaim']
        delta = replay['delta_vs_ref']
        self.assertEqual(replay['cases'], 48)
        self.assertLess(delta['guard']['command_reads'][-1], 0)
        for key in ('irq', 'polls', 'max_lag_ns'):
            self.assertEqual(delta['guard'][key], [0]*4)
        self.assertLess(delta['coal-64-both']['irq'][0], 0)
        self.assertGreater(delta['coal-64-both']['irq'][-1], 0)
