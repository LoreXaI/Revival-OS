import unittest
from itertools import product

if __package__:
    from .layout import Layout, RPC, SIZE, WINDOWS, matching, rr_share, summarize
else:
    from layout import Layout, RPC, SIZE, WINDOWS, matching, rr_share, summarize


class GeometryTest(unittest.TestCase):
    def test_stripes_exhaustively(self):
        for level, n in (("raid0", 2), ("raid0", 3), ("raid0", 4), ("raid10", 4),
                         ("f2", 4), ("o2", 4), ("raid5", 3), ("raid5", 4), ("raid6", 4)):
            for c in (64, 512):
                g = Layout(level, n, c)
                occupied = set()
                for x in range(0, SIZE * g.width, c):
                    copies, parity, run = g.placement(x)
                    self.assertEqual(run, c)
                    self.assertEqual(len(parity), g.parity)
                    self.assertEqual(len(copies), 2 if level in ("raid10", "o2", "f2") else 1)
                    self.assertTrue(set(d for d, _ in copies).isdisjoint(parity))
                    for d, offset in copies:
                        self.assertTrue(0 <= d < n and 0 <= offset <= SIZE - c)
                        self.assertNotIn((d, offset), occupied)
                        occupied.add((d, offset))
                self.assertEqual(len(occupied), (n - g.parity) * SIZE // c)

    def test_parity_rotates(self):
        for level, owners in (("raid5", [0, 1, 2, 3, 0, 1]),
                              ("raid6", [1, 2, 0, 1, 3, 0, 2, 3])):
            g = Layout(level, 4)
            self.assertEqual([g.placement(x * g.chunk)[0][0][0] for x in range(len(owners))],
                             owners)

    def test_near_far(self):
        self.assertEqual(Layout("raid10", 4).placement(516)[0], ((2, 4), (3, 4)))
        self.assertEqual(Layout("f2", 4).placement(1540)[0], ((3, 4), (0, 65540)))
        self.assertEqual(Layout("o2", 4).placement(1540)[0], ((3, 4), (0, 516)))
        self.assertEqual(Layout("raid10", 4).horizon(1024), [4, 2, 4, 256])
        self.assertEqual(Layout("f2", 4).horizon(1024), [4, 2, 3, 342])

    def test_windows(self):
        for g in (Layout("raid1", 2), Layout("linear", 2), Layout("raid0", 3),
                  Layout("raid6", 4), Layout("raid10", 4)):
            for w in WINDOWS:
                for start in (0, 508, 65532, 80000):
                    parts = list(g.pieces(start, w))
                    self.assertEqual(sum(length for _, length, _ in parts), w)
                    for x, length, copies in parts:
                        self.assertTrue(0 < length <= RPC)
                        ends = g.placement(x + length - 1)[0]
                        self.assertEqual(tuple((d, loc + length - 1) for d, loc in copies), ends)
                    spans, first, upper, bound = g.horizon(w, start)
                    self.assertTrue(1 <= first <= upper <= min(spans, g.n))
                    self.assertTrue(bound <= w <= upper * bound)

    def test_mapping_does_not_guarantee_balance(self):
        for g, boundary in ((Layout("raid0", 4), 512), (Layout("linear", 2), SIZE)):
            self.assertEqual(g.horizon(256), [1, 1, 1, 256])
            self.assertEqual(g.horizon(256, boundary - 4), [2, 2, 2, 252])
        g = Layout("raid0", 4)
        self.assertEqual(g.horizon(2048), [8, 4, 4, 512])
        self.assertEqual(summarize([p for i in range(8) for p in g.pieces(i * 2048, RPC)]),
                         [8, 1, 1, 2048])

    def test_matching_exhaustive_small_graphs(self):
        choices = [(0,), (1,), (1, 2), (0, 1, 2)]
        for owners in product(choices, repeat=4):
            self.assertEqual(matching(owners), max(len(set(row)) for row in product(*owners)))

    def test_limit_commit_vs_request(self):
        for level, n, opt, ra, request in (
                ("raid0", 4, 2048, 4096, 512), ("raid10", 4, 1024, 2048, 1280),
                ("raid5", 4, 1536, 3072, 1024), ("raid6", 4, 1024, 2048, 1024),
                ("raid1", 2, 0, 128, 1280)):
            lim = Layout(level, n).limits()
            self.assertEqual((lim["io_opt"], lim["ra_commit"], lim["max_request"]),
                             (opt, ra, request))
            self.assertEqual(lim["ra_sequential"], 2 * ra)
            self.assertEqual(lim["io_pages"] * 4, request)
        self.assertEqual(Layout("raid10", 4, 64).limits()["ra_commit"], 256)
        self.assertEqual(Layout("raid1", 2).limits(member_opt=128)["ra_commit"], 256)
        self.assertEqual(Layout("raid1", 2).limits(previous=1024)["ra_commit"], 1024)
        self.assertEqual(Layout("raid0", 3).limits(member_opt=1024)["io_opt"], 3072)

    def test_alias_and_region_phase(self):
        self.assertEqual(rr_share(0, 8192, 256, 128), [8192, 0])
        self.assertEqual(rr_share(128, 8192, 256, 128), [0, 8192])
        self.assertEqual(rr_share(0, 8192, 64, 128), [4096, 4096])
        self.assertEqual(rr_share(3584, 1024, 256, 4096), [512, 512])
        self.assertEqual(rr_share(0, 1024, 256, 4096), [1024, 0])
        self.assertEqual(rr_share(65532, 256, 256, 4096), [252, 4])

    def test_reject_out_of_scope(self):
        for spec in (("raid6", 3), ("raid10", 2), ("single", 2), ("raid1", 0)):
            with self.assertRaises(ValueError):
                Layout(*spec)
        with self.assertRaises(ValueError):
            Layout("single", 1).horizon(256, SIZE - 128)


if __name__ == "__main__":
    unittest.main()
