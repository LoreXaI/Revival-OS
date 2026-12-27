# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import f6_layout as f


class LayoutTest(unittest.TestCase):
    def test_extract(self):
        f.check_tables(f.FOLDER)
        self.assertEqual(len(f.costs(f.FOLDER)), 152)

    def test_phase_extremes(self):
        # Exhaustive independent cuts, including the 512/513 transition.
        for n in (*f.BATCHES,131168,144):
            cuts = set(range(f.SLOT,n,f.SLOT))
            counts = []
            for a in range(f.PAGE):
                data = 1 + len(cuts.union(range(f.PAGE-a,n,f.PAGE)))
                self.assertEqual(data, f.links(n,a))
                counts.append(f.operation(n,a)[4])
            self.assertEqual(f.full_lot(n)['descriptors'], [min(counts),max(counts)])
        self.assertEqual([f.operation(130560,a)[2] for a in (512,513)], [2,3])

    def test_budget(self):
        for n,misses in ((122880,0),(130560,3583),(131040,4063),(131072,4095)):
            self.assertEqual(sum(not f.readable(n,a,131072) for a in range(f.PAGE)), misses)
        for n in (*f.BATCHES,131168):
            self.assertTrue(all(f.readable(n,a,135168) for a in range(f.PAGE)))

    def test_prefixes(self):
        self.assertEqual(f.lots('split144',131072,262144),
                         ((144,131072,131072),(131072,131072,96)))
        self.assertEqual(f.lots('iov_first128',131216,262144),
                         ((131216,131072),(131168,131072)))
        for args in [('iov',131216,131072), ('split144',131072,262145),
                     ('iov',131072,9*f.MIB), ('bogus',122880,262144)]:
            with self.assertRaises(ValueError):
                f.lots(*args)

    def test_copy_and_map(self):
        for k in f.READS:
            for mib in (49,4097):
                n = (mib*1024+k-1)//k
                for m,b in f.PLANS:
                    d = f.describe(m,b,k,mib)
                    self.assertEqual(d['reads'],n)
                    self.assertEqual(d['af_alg_input_B'], 2*mib*f.MIB+240*n)
                    self.assertEqual(d['map_sg'],d['unmap_sg'])
                    self.assertEqual(d['map_sg'],2*(d['cbc']+d['ecb']))
                    self.assertEqual(d['calls'],d['map_sg']+12*n)
                    self.assertEqual(d['user_copy_spans']-d['memcpy_from_msg_calls'],
                                     3*n if m.startswith('iov') else 0)
                    self.assertEqual(d['payload_gather_B'],(b-144)*n if m=='direct' else 0)
                    self.assertGreaterEqual(d['other_span_B'],0)

    def test_stall_is_injected(self):
        args = ('iov',135168,1024,4097,12)
        plain = f.continuity(*args,'sensitivity')
        stalled = f.continuity(*args,'interruption')
        self.assertEqual(stalled['duration_ns']-plain['duration_ns'],5*f.NS)
        self.assertEqual(stalled['over_500ms'],1)
        self.assertEqual(plain['over_500ms'],0)
        self.assertEqual(len(stalled['crossing_gap_ns']),3)
        with self.assertRaises(ValueError):
            f.continuity('iov',135168,1024,4097,12,'fit')
