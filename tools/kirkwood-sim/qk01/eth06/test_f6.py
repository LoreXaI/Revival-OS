# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from . import f6_rearm, f6_service as f


class Delivery(unittest.TestCase):
    def test_reference(self):
        for cap in (256, 832, 1024, 1792, 8192):
            for batch in (1, 4):
                base = f.services.cadence(49*f.MIB, cap*1024, 12*f.MIB, batch)
                got = f.delivery(49*f.MIB, cap*1024, 12*f.MIB, batch, 0, 0)
                for k in ('duration_ns','min_1s_MiB_s','min_5s_MiB_s','max_gap_ns'):
                    self.assertEqual(got[k], base[k])

    def test_nonintegral_tail_and_cost(self):
        got = f.delivery(4097*f.MIB, 8*f.MIB, 4*f.MIB, 4, 250, 100000)
        self.assertEqual(got['duration_ns'], 4097*250000000+513*250000+100000000)
        self.assertEqual(got['events'], 129)
        self.assertEqual(got['max_gap_ns'],8101000000)
        self.assertEqual(got['min_5s_MiB_s'],0)
        with self.assertRaises(ValueError):
            f.delivery(1,1,1,0,0,0)

    def test_replay(self):
        s = f.replay()
        self.assertEqual(len(s['callback_order']),12)
        self.assertEqual(s['stock']['reads'],7)
        self.assertEqual(s['callback_order'][4]['held_reads'],0)
        self.assertGreater(s['guest']['turn83'][4]['default_max_gap_ns'],500000000)

    def test_dma_fragments(self):
        one = f.mapping(65536,1448,32,4096,4096)
        self.assertEqual((one['frames'],one['old_maps'],one['optimistic_maps']),(46,61,17))
        self.assertEqual(one['descriptors'],107)
        split = f.mapping(1448*4,1448,4,1448,1448)
        self.assertEqual(split['avoided'],0)
        with self.assertRaises(ValueError):
            f.mapping(65536,1448,46,512,512)


class Completion(unittest.TestCase):
    def test_no_second_arrival(self):
        for missed in (False,True):
            a,b = (f6_rearm.cycle(16, 8, dict(tx=0,rx=0), missed, None, v)
                   for v in (False,True))
            self.assertEqual(a['irq'],b['irq'])
            self.assertEqual(a['writes']-b['writes'],int(missed))

    def test_fault_matrix(self):
        rows=f6_rearm.run()['contexts']
        self.assertEqual(sum(r['matched'] for r in rows),864)
        self.assertEqual(rows[0]['changed'],0)
        self.assertEqual(rows[3]['deltas']['irq'],{'0':36,'-1':108})
        for row in rows:
            self.assertFalse(any(int(k)>0 for k in row['deltas']['writes']))


class Accounting(unittest.TestCase):
    def test_denials_and_tick_uncertainty(self):
        from .f6 import audit
        report = audit()
        self.assertEqual(len(report['by_window']), 14)
        self.assertEqual(sum(r['denied'] for r in report['completions']), 11)
        self.assertTrue(all(r['low'] < 0 < r['high'] for r in report['on_minus_off']))

    def test_cache(self):
        from .f6_cache import simulate, run
        self.assertEqual(len(run()['contexts']), 54)
        r = simulate(16, 16, True, 0, True, True)
        self.assertEqual((r['alloc_calls'], r['tx_to_rx'], r['final']), (0, 1024, 0))
        cold = simulate(16, 16, False, 0, True, True)
        self.assertEqual((cold['alloc_calls'], cold['tx_to_rx'], cold['final']), (1, 1008, 16))
        full = simulate(1, 1, True, 63, True, True, 1)
        self.assertEqual((full['peak'], full['freed'], full['tx_to_rx']), (64, 32, 0))
        with self.assertRaises(ValueError):
            simulate(1, 1, True, 64, True, True)


class Causality(unittest.TestCase):
    def test_inverse(self):
        from .f6_ack import response, ambiguity
        pair = ambiguity()
        self.assertNotEqual(pair['duplicate_first']['order'], pair['already_in_progress']['order'])
        self.assertEqual(response(5, 3, 2)['order'], 'tie')
        self.assertEqual(response(2, 3, 2)['first'], 2)

    def test_retrans(self):
        from .f6_history import run
        cases = run()
        free = [r for r in cases['per_flow_84'] if r['direction']=='rx' and not r['offer']]
        self.assertEqual(len(free), 6)
        self.assertEqual(sum(r['tails_if_two_lengths'] is None for r in free), 5)
        for group in ('per_window_85','per_flow_83','f1_group_totals'):
            for r in cases[group]:
                if r['direction']=='rx' and r['retrans']:
                    self.assertTrue(r['matches_tail_only'])

    def test_bounds(self):
        from .f6_envelope import bounds
        def sample(a,b,n):
            ip = 'Ip: InReceives InHdrErrors InAddrErrors InUnknownProtos InDiscards ReasmReqds\nIp: {} 0 0 0 0 0\n'
            return ip.format(a)+'IpExt: InNoECTPkts InECT0Pkts InECT1Pkts InCEPkts InCsumErrors\nIpExt: %d 0 0 0 0\n'%n+ip.format(b)
        x, y = sample(10,12,100), sample(32,35,300)
        self.assertEqual(bounds(x,y,190)['low'], 8)
        self.assertEqual(bounds(x,y,190)['high'], 10)
        with self.assertRaises(ValueError):
            bounds(y,x,190)
