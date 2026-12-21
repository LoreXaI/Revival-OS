# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared-calendar and T0-bridge regressions. All data synthetic."""
from unittest import TestCase

from eth06 import completion as c, completion_probe as probe
from eth06 import segmentation as seg


class Scheduling(TestCase):
    def test_baseline_against_frozen_path(self):
        for limit in (1, 8, 32):
            a = c.run(4, None, limit, 'submit', 0)
            b = seg.path(4,125_000_000,limit)
            for x,y in [('frames','tx_frames'),('irq','irq'),('polls','polls'),
                        ('interrupt_requests','tx_skb'),('peak','tx_peak_desc'),
                        ('descriptors','tx_desc'),('p95_data_ns','data_p95_ns'),
                        ('p95_poll_ns','poll_p95_ns')]:
                self.assertEqual(a[x], b[y])
            self.assertEqual(sum(a['joint'].values()), a['polls'])
            self.assertEqual(a['busy_ns'], a['task_ns']+a['irq_ns']+a['napi_ns'])

    def test_alternating_is_same_calendar(self):
        a = c.run(4,None,8,'reclaim',250)
        b = c.run(2,15_625_000,8,'reclaim',250)
        self.assertEqual(a,b)
        aligned = c.run(2,0,8,'reclaim',250)
        self.assertEqual(a['payload_B'], aligned['payload_B'])
        self.assertNotEqual(aligned['peak'], b['peak'])

    def test_unpriced_and_equal_charge(self):
        self.assertFalse(any(c.contrast(8,None,32,0)['reclaim_minus_submit'].values()))
        a = c.run(4,None,8,'submit',1000)
        b = c.run(4,None,8,'reclaim',1000)
        self.assertEqual(a['task_ns']-b['task_ns'], a['descriptors']*1000)
        self.assertEqual(a['charge_ns'], b['charge_ns'])
        self.assertEqual(a['dma_ns'], b['dma_ns'])
        self.assertGreater(b['p95_poll_ns'],a['p95_poll_ns'])

    def test_invalid_inputs(self):
        for args in [(3,None,8,'submit',0), (4,15625000,8,'submit',0),
                     (2,-1,8,'submit',0), (2,None,0,'submit',0),
                     (2,None,8,'submit',True), (2,None,8,'both',0),
                     (2,None,8,'submit',0,1)]:
            with self.assertRaises(ValueError):
                c.run(*args)


def empty_bank():
    keys = ('xmit busy drop linear tso segments small descriptors map_tso_fail '
            'map_head_fail map_frag_fail stops wakes peak polls zero repoll complete '
            'denied tx_desc rx_desc refill_ok refill_fail rx_alloc_fail rx_map_fail '
            'kicks map_tso_ok map_head_ok map_frag_ok rx_map_ok unmap_single '
            'unmap_page unmap_rx coherent_reclaim linear_ok wake_locks reclaim_locks '
            'forced ie_head ie_frag ie_tso ie_normal ie_forced ie_missing_skb '
            'reclaim_owned reclaim_empty')
    return dict(schema='t0-h3-v4',source='ring_source',bank=0,stride=1,
                saved=0,seen=0,lost=0,irq_entries=0,totals=dict.fromkeys(keys.split(),0),
                occupancy=dict(edges=[0,1,16,64,148,256,295,384],post_submit=[0]*8,
                               post_reclaim=[0]*8),
                causes={k:dict(exclusive_hist=[0]*17) for k in ('irq','napi')},
                polls=[],fit_allowed=False)


def read(bank):
    return probe.review(bank,continuous=True,fresh_peak=True)


class Probe(TestCase):
    def test_exclusive_partition(self):
        counts = probe.classes([1]*17)
        self.assertEqual(counts['observations'],17)
        self.assertEqual(counts['mixed'],11)
        self.assertEqual(counts['tx_including_mixed'],8)
        self.assertEqual(counts['tx_only'],1)
        self.assertEqual(counts['tx_end_only'],1)
        self.assertEqual(counts['ext_summary_only'],1)

    def test_missing_and_zero_are_distinct(self):
        r = read(empty_bank())
        self.assertEqual(r['irq']['observations'],0)
        self.assertIsNone(r['denominator_ratios']['ie_normal_per_irq'])
        self.assertIsNone(r['sample']['body_elapsed_p95_ns'])
        self.assertIsNone(r['map_cpu_ns'])
        self.assertFalse(r['fit_allowed'])

    def test_preexisting_descriptor_and_denied_completion(self):
        bank = empty_bank()
        bank.update(saved=1,seen=1,irq_entries=1)
        bank['causes']['irq']['exclusive_hist'][6]=1
        bank['causes']['napi']['exclusive_hist'][0]=1
        bank['occupancy']['post_reclaim'][0]=1
        bank['totals'].update(polls=1,complete=1,denied=1,tx_desc=1,ie_normal=1,
                              unmap_single=1,reclaim_locks=1)
        bank['polls']=[dict(poll_id=1,bank=0,clock='mock_ticks',tx_desc=1,rx_desc=0,
                            refill_attempts=0,no_rearm=None,complete_done=False,
                            body_elapsed_ns=100,irq_entries=[0,0])]
        r=read(bank)
        self.assertEqual(r['request_balance'],-1)
        self.assertEqual(r['sample']['outcomes'],dict(denied=1))
        self.assertEqual(r['irq']['mixed'],1)
        self.assertEqual(r['irq']['tx_only'],0)
        self.assertEqual(r['sample']['work'],dict(tx=1))
        self.assertIsNone(r['sample']['body_elapsed_p95_ns'])
        bank['totals']['ie_missing_skb']=1
        self.assertIn('ie_missing_skb',read(bank)['stop_flags'])
        self.assertFalse(read(bank)['denominator_ratios'])

    def test_reject_incomplete_or_relabelled(self):
        for change in (dict(fit_allowed=True),dict(saved=1),dict(irq_entries=1),
                       dict(lost=1),dict(bank=True),dict(schema='t0-h3-v3')):
            with self.assertRaises(ValueError):
                read(empty_bank() | change)
        with self.assertRaises(ValueError):
            probe.review(empty_bank(), continuous=False,fresh_peak=True)
