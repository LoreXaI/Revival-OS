# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .front import END
from .streams04b import suite


class Streams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = suite()
        cls.r = cls.data['results']

    def test_native_and_serialization(self):
        separate = self.r['two_ports-512']
        self.assertEqual(separate['both_MiB_s'], 152.122)
        self.assertEqual(separate['jumps'], [0,0])
        self.assertEqual(separate['by_reader_member_KiB'], [[271232,0],[0,271232]])
        self.assertEqual(self.r['same_far-512'], separate)
        self.assertLess(self.r['one_port-512']['both_MiB_s'], 110)
        self.assertGreater(self.r['serial_worker-512']['first_ms'][1], separate['first_ms'][1])

    def test_cache_identity_and_retention(self):
        same = self.r['same_offset-512']
        self.assertEqual(same['physical_KiB'], same['pending_shared_KiB'])
        self.assertEqual(2*same['physical_KiB'], 2*END+same['logical_tail_KiB'])
        self.assertEqual(self.r['lag8-512']['shared_KiB'], same['physical_KiB']-8192)
        self.assertEqual(self.r['lag8_short_cache-512']['shared_KiB'], 0)

    def test_stagger(self):
        self.assertEqual([sum(self.data['stagger'][k]['jumps']) for k in ('11','12','13')],
                         [0,135,0])
        self.assertEqual(self.data['stagger_buffered']['12']['jumps'], [0,0])
        self.assertGreater(self.r['short-512']['first_ms'][1], self.r['short_late-512']['first_ms'][1])
        self.assertIsNone(self.r['short-512']['rest_p99_ms'][1])

    def test_wire_and_storage(self):
        cases = self.data['delivery']
        self.assertEqual([cases[f'110-{q}-0']['per_reader_MiB_s'][0] for q in (0,384)],
                         [60.337,98.279])
        for q in range(0,513,64):
            r = cases[f'76.5-{q}-0']
            self.assertLess(r['both_MiB_s'],153)
            self.assertEqual(r['physical_KiB'],self.r['two_ports-0']['physical_KiB'])
        self.assertEqual(cases['76.5-320-0']['both_MiB_s'],152.501)

    def test_first_access(self):
        cases = self.r
        self.assertAlmostEqual(cases['delayed_peer-512']['first_ms'][1]
                               - cases['two_ports-512']['first_ms'][1], 400)
        self.assertLess(cases['slow_peer-512']['both_MiB_s'],80)
