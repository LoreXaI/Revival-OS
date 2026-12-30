"""SIM-09 Ethernet invariants and counterexamples, no timing fit."""
import json
import unittest

from . import ethernet as eth


def dataset():
    root = eth.EVIDENCE / 'h3-timing/v1'
    return {k: json.loads((root / (k + '.json')).read_bytes())
            for k in ('receive', 'storage', 'profile', 'idle', 'background', 'rx_controls')}


class Ethernet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = eth.evaluate(dataset())
        cls.cases = cls.report['synthetic']['cases']

    def test_scopes(self):
        o = self.report['observed']
        self.assertEqual((o['collections']['irq']['collections'], o['frame_irq_separate']), (971, 915))
        self.assertEqual((o['collections']['irq']['R_without_E'], o['collections']['poll']['R_without_E']),
                         (602, 86))
        self.assertEqual((o['guard_read_opportunities'], o['tx_work_only_polls']), (688, 324))
        self.assertEqual((o['reclaimed_after_rx_only_entry'], o['of_which_found_tx_during_poll']), (37, 37))
        self.assertIsNone(o['avoidable_irq'])
        self.assertIsNone(o['net_cpu_gain'])
        self.assertEqual(json.loads(json.dumps(self.report, allow_nan=False)), self.report)

    def test_wrong_inputs(self):
        data = dataset()
        data['profile']['tx_us'] = 64
        with self.assertRaises(ValueError):
            eth.evaluate(data)
        data = dataset()
        data['receive']['ge0']['ge0-01/1']['observed']['driver']['irq_entries'] = 915
        with self.assertRaises(ValueError):
            eth.evaluate(data)

    def test_guard_does_not_change_timing_or_credits(self):
        for case in self.cases.values():
            for field in ('irq', 'polls', 'tx_tail_max_lag_ns', 'merged_polls_with_E'):
                self.assertEqual(case[field][0], case[field][1])
        self.assertEqual(self.cases['isolated']['guard_reads_omitted'], 0)
        self.assertGreater(self.cases['shifted_R']['guard_reads_omitted'], 0)
        # Without END a mixed RX+completion still saves a read. Match
        # independent RX to the first writeback without importing any polls.
        ref, guard, *_ = eth._paired(seg=20, n=5, rx=eth.RX, period=246079, phase=248080)
        self.assertGreater(ref['cause_RT'], 0)
        self.assertEqual(ref['command_reads'] - guard['command_reads'],
                         ref.get('cause_R', 0) + ref['cause_RT'])

    def test_isolated_irq_window(self):
        boundary = self.report['synthetic']['crossover']
        self.assertEqual(boundary['delayed_T_only_extra_irq_wait_ns_half_open'], [1000, 65000])
        self.assertEqual([x[2]-x[0] for x in boundary['irq_by_wait']], [0,1,1,1,1,1,0])
        self.assertEqual(self.cases['isolated']['irq'], [1,1,2,1,1,2])
        self.assertEqual(self.cases['isolated']['tx_tail_max_lag_ns'], [4000,4000,69000,68000,4000,68000])

    def test_sign_is_not_robust(self):
        burst = self.cases['burst']
        self.assertEqual(burst['irq'], [37,37,38,12,38,12])
        self.assertGreater(burst['tx_tail_max_lag_ns'][3], burst['tx_tail_max_lag_ns'][0])
        self.assertGreater(self.cases['sparse']['irq'][3], self.cases['sparse']['irq'][0])
        self.assertLess(self.cases['shifted_R']['irq'][3], self.cases['shifted_R']['irq'][0])
        self.assertEqual(self.cases['continuous']['merged_polls_with_E'][0], 1)
        self.assertEqual(self.cases['drained']['merged_polls_with_E'][0], 36)
        self.assertEqual(self.cases['continuous']['irq'][:3], [71,71,70])
        self.assertEqual(self.cases['drained']['irq'][:3], [71,71,104])

    def test_repoll_not_an_irq(self):
        single = self.cases['last_TSO']
        self.assertEqual(single['irq'][0], 1)
        self.assertEqual(single['polls'][0], 2)
        self.assertGreater(self.cases['busy_core']['tx_tail_max_lag_ns'][0], 500000)
        with self.assertRaises(ValueError):
            eth._paired(seg=32, period=10000, rx=0, n=50)

    def test_no_future_rx(self):
        loss = self.report['synthetic']['lost_opportunities']
        paths = loss['PDE_no_future_RX_fetched_retired']
        self.assertEqual(paths['ref'], [True, True])
        self.assertEqual(paths['producer'], [False, False])
        self.assertEqual(paths['rx'], [False, False])
        gaps = loss['gap_ns_zero_means_silent']
        self.assertEqual(gaps['ref@0']['blocked_offers'], 0)
        self.assertEqual(gaps['quiet@0']['blocked_offers'], 79)
        self.assertEqual(gaps['quiet@0']['extra_checks'], 0)
        self.assertEqual(gaps['quiet@249920']['blocked_offers'], 0)
        self.assertGreater(gaps['quiet@249920']['max_lag_ns'], 5000000)
        self.assertGreater(gaps['quiet@499840']['repoll'], gaps['quiet@249920']['repoll'])
