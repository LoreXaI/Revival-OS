import unittest

import study as s


class Paired(unittest.TestCase):
    def test_histograms(self):
        for name, sizes in s.PATTERNS.items():
            first, second = list(s.releases(name))[-2:]
            self.assertListEqual(sorted(first[1]), sorted(second[1]))
            self.assertNotEqual(first[1], second[1])
            self.assertEqual(len(first[1]), len(sizes))

    def test_price(self):
        self.assertEqual(s.tie(120, 180, 3, 60), 2)
        self.assertEqual(s.tie(0, 180, 2, 60), -1)
        self.assertIsNone(s.tie(0, 100, 3, 0))

    def test_boundary_and_fallback(self):
        frames = [(128, s.MS, False, False), (129, s.MS, False, False)]
        for inject, copies in ((0, 1), (1, 0)):
            r = s.pages.simulate([(0, frames)], 'R3', 32, copybreak=128,
                                 copy_fail_at=inject, audit=True)
            self.assertEqual(r['counts']['copies'], copies)
            self.assertEqual(r['counts']['copy_fallback'], inject)
            self.assertEqual(r['counts']['packets'], 2)
            self.assertTrue(r['drained'])

    def test_four_quarters(self):
        for n in (1, 4, 5):
            r = s.pages.simulate([(0, [(512, s.MS, False, False)] * n)],
                                 'R3', 32, copybreak=512, audit=True)
            self.assertEqual(r['counts']['frag'], n)
            self.assertEqual(r['counts']['pages'], (n + 3) // 4)

    def test_alias(self):
        for cut in s.CUTS:
            a = s.pages.simulate([(0, [(60, s.MS, False, False)] * 16)],
                                 'R3', 32, copybreak=cut, audit=True)
            if cut == min(s.CUTS):
                base = a
            self.assertEqual(base, a)


if __name__ == '__main__':
    unittest.main()
