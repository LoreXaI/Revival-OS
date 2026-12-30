# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

if __package__:
    from . import probe as p
else:
    import probe as p


class Probe(unittest.TestCase):
    def test_guest(self):
        rows = p.replay()
        g6, g7 = rows['G6'], rows['G7']
        self.assertEqual([g6[k]['retx_cases'] for k in ('ready','hold','wait')], [0,20,18])
        self.assertEqual((g7['events'], g7['firings']), (33447,64))
        self.assertEqual(g7['hold'], {'1tick/1copy':18, '21tick/0copy':6})
        self.assertEqual({k:sum(v.values()) for k,v in g7['lengths_B'].items()},
                         dict(new=19, no_data=18, no_credit=27))

    def test_lengths(self):
        self.assertEqual(65536 % p.MSS, 376)
        for size,k in zip(p.SIZES, (153,7,3,8), strict=True):
            r = p.signature(size)
            self.assertEqual(r['blocks_64KiB'], k)
            self.assertEqual((65536-r['skip_B_from_last_block']) % p.MSS, size)
            for reason in ('no_credit','no_data'):
                self.assertEqual(p.reason(r[reason]['head_B'], r[reason]['credit_B']), reason)
        self.assertEqual([sum(v) for v in p.matrix()['ambiguous_3552_B']], [3552]*2)

    def test_small_head(self):
        self.assertEqual(p.reason(112,112), 'new')
        self.assertEqual(p.reason(112,111), 'no_credit')
        self.assertEqual(p.reason(0,0), 'both_exhausted')
        self.assertEqual(p.race(40_000, clone=True)['outcome'], 'rearm')
        self.assertEqual(p.race(40_000, other_recovery=True)['outcome'], 'outside_TLP')

    def test_order(self):
        w = p.paths(75)
        self.assertEqual(w['guard'], w['native'])
        self.assertEqual(w['native']['delivery_ns'], 46450)
        self.assertEqual(w['extra']['delivery_ns'], 53720)
        self.assertEqual(w['rx_first']['delivery_ns'], 4370)
        self.assertEqual(len({v['drain_ns'] for v in w.values()}),1)
        self.assertEqual([p.race(w[k]['delivery_ns'])['outcome']
                          for k in ('rx_first','native')], ['acked','no_data'])

    def test_moderation(self):
        self.assertGreater(p.poll(0,earlier=True)['delivery_ns'],p.poll(75,earlier=True)['delivery_ns'])
        self.assertLess(p.poll(0)['delivery_ns'],p.poll(75)['delivery_ns'])

    def test_tie_and_reader(self):
        self.assertEqual(p.race(4370, due=15090)['outcome'], 'tie')
        self.assertEqual(p.race(4370, phase=32000)['outcome'], 'tie')
        early = p.race(4370, reader=96_000)
        self.assertEqual(early['outcome'], 'acked')
        self.assertGreater(early['usable_window_ns'], 32_000)

    def test_gap_and_late_ack(self):
        for opts in (dict(gap=96_000),dict(phase=96_000)):
            self.assertEqual(p.race(4370, **opts), p.race(46450, **opts))
        self.assertEqual(p.race(4370,delay=1_000_000)['outcome'], 'no_data')


if __name__ == '__main__':
    unittest.main()
