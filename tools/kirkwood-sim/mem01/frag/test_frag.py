"""Run from mem01 with python3 -B -m unittest frag.test_frag."""
import unittest
from random import Random

from model import simulate as whole
from model.pages import Buffer
from .split import Head, Pair, BIAS, stats, simulate


def packet(size=64, hold=0, clone=False):
    return size, hold, False, clone


class SplitTests(unittest.TestCase):
    def runq(self, batches, threshold=0, **kwargs):
        return simulate(batches, "R4C" if threshold else "R4", copybreak=threshold,
                        audit=True, **kwargs)

    def test_layout_and_stale_identity(self):
        p = Buffer()
        p.mapped, p.refs, p.where = True, 1, "local"
        pair = Pair(p)
        a, b = Head(pair), Head(pair)
        self.assertEqual(a.windows(), ((0, 2048), (32, 1568), (1792, 2048)))
        self.assertEqual(b.windows(), ((2048, 4096), (2080, 3616), (3840, 4096)))
        for head in (a, b):
            (lo, hi), (start, end), (sh, top) = head.windows()
            self.assertTrue(lo <= start < end <= sh < top == hi)
            self.assertTrue(all(x % 32 == 0 for x in (lo, hi, start, end, sh, top)))
        p.uses += 1
        with self.assertRaises(RuntimeError):
            a.check()

    def test_pp_ref_drain(self):
        p = Buffer()
        p.mapped, p.refs, p.where = True, 1, "local"
        pair, c = Pair(p), stats()
        self.assertFalse(pair.unref(1, c))
        self.assertFalse(pair.unref(BIAS-2, c))
        self.assertTrue(pair.unref(1, c))
        self.assertEqual((pair.refs, c["pp_atomic_sub"], c["pp_last_fast"]), (1, 2, 1))

    def test_idle_odd_even(self):
        for ring in (1, 2, 3, 63, 64, 127, 128, 129):
            r = self.runq([], ring=ring, bulk_limit=1)
            n = (ring+1)//2
            self.assertEqual((r["init"]["map"], r["peak_pages"]), (n, n))
            self.assertEqual(r["cleanup"]["unmap"], n)
            self.assertEqual(r["cleanup"]["sync_cpu_bytes"], 2048*ring)
            self.assertEqual(r["cleanup"]["sync_dev_bytes"], 4096*(n-1))
            self.assertEqual(r["cleanup"]["bias_drain"], 1)

    def test_direct_reset_requires_next_allocation(self):
        r = self.runq([(0, [packet()]), (1, [packet()])], ring=1, bulk_limit=1)
        a, b = r["polls"]
        self.assertEqual((a["second_half"], a["sync_dev"], a["bias_drain"]), (1, 0, 0))
        self.assertEqual((b["first_half"], b["sync_dev_bytes"], b["bias_recycle"]), (1, 4096, 1))
        self.assertEqual((r["peak_pages"], r["counts"]["map"], r["counts"]["remote"]), (1, 0, 0))

    def test_slow_partner_and_clone(self):
        r = self.runq([(0, [packet(64, 17, True), packet(64, 7)])], ring=2,
                      horizon_ns=8, bulk_limit=1)
        self.assertEqual((r["end_held"], r["end_stack_pages"], r["end_pages"]), (1, 1, 2))
        self.assertEqual((r["counts"]["sync_dev"], r["counts"]["map"]), (1, 1))
        self.assertEqual((r["after"]["remote"], r["after"]["sync_dev"]), (1, 1))
        self.assertEqual((r["little"]["pool_hold_ns"], r["little"]["unique_page_area_ns"],
                          r["little"]["unique_page_tail_ns"]), (24, 8, 9))

    def test_boundary_copy_failure(self):
        for limit in (64, 128, 256, 512):
            r = self.runq([(0, [packet(limit, 3), packet(limit+1), packet(limit, 5)])],
                          threshold=limit, copy_fail_at=2)
            c = r["counts"]
            self.assertEqual((c["copy_bytes"], c["copies"], c["copy_fallback"]), (limit, 1, 1))
            self.assertEqual((r["end_stack_pages"], r["end_fragments"]), (1, 1))

    def test_low_memory_fallback_and_retry(self):
        r = self.runq([(0, [packet(64, 1)]), (2, [])], threshold=128, ring=2, budget_pages=1)
        self.assertEqual((r["counts"]["copy_fallback"], r["counts"]["failures"]), (1, 2))
        r = self.runq([(0, [packet(64, 1), packet()]), (2, [])], threshold=128, ring=2,
                      budget_pages=1)
        self.assertEqual((r["counts"]["copy_fallback"], r["counts"]["failures"],
                          r["end_ring"]), (2, 1, 2))

    def test_unpublished_map_and_alloc(self):
        r = self.runq([(1, [])], fail_map_at=1, ring=3, bulk_limit=1)
        self.assertEqual((r["init"]["map_errors"], r["init"]["publish"], r["end_ring"]), (1, 0, 3))
        r = self.runq([(1, [])], fail_alloc_at=2, ring=3)
        self.assertEqual((r["init"]["publish"], r["counts"]["second_half"]), (1, 1))

    def test_equal_offer_and_stack_area(self):
        rng = Random(130)
        batches = [(100*i, [(rng.choice([64, 1514]), rng.randrange(200), rng.randrange(2),
                             rng.randrange(2)) for _ in range(rng.randrange(1, 65))])
                   for i in range(35)]
        for threshold in (0, 128):
            a = self.runq(batches, threshold=threshold, reject_every=7, capacity=31)
            b = whole(batches, "R3" if threshold else "R2", 31, reject_every=7,
                      copybreak=threshold, audit=True)
            for k in ("packets", "bytes", "copies", "copy_bytes", "clones", "drops"):
                self.assertEqual(a["counts"][k], b["counts"][k])
            for k in ("area_ns", "tail_ns", "pool_hold_ns", "pool_area_ns"):
                self.assertEqual(a["little"][k], b["little"][k])

    def test_pressure_odd_wrap(self):
        rng = Random(47)
        for capacity in (1, 31, 32, 33, 64):
            batches = [(t, [packet(rng.randint(64, 1530), rng.randrange(8), rng.randrange(2))
                             for _ in range(21)]) for t in range(18)]
            r = self.runq(batches, threshold=512, capacity=capacity, budget_pages=32,
                          ring=31, bulk_limit=11, reject_every=3, fail_alloc_at=55)
            self.assertLessEqual(r["peak_pages"], 32)
            self.assertTrue(r["drained"])

    def test_neighbour_dependence(self):
        rows = []
        for paired in (True, False):
            data = [packet(64, 4200 if (i%4 < 2 if paired else i%2 == 0) else 0)
                    for i in range(64)]
            rows.append(self.runq([(0, data)], horizon_ns=4200))
        first, second = rows
        self.assertEqual(first["little"]["pool_hold_ns"], second["little"]["pool_hold_ns"])
        self.assertEqual(first["little"]["unique_page_area_ns"], 16*4200)
        self.assertEqual(second["little"]["unique_page_area_ns"], 32*4200)
        self.assertEqual((first["peak_stack_pages"], second["peak_stack_pages"]), (32, 32))

    def test_limits(self):
        with self.assertRaises(ValueError):
            self.runq([(1, [packet(1531)])])
        with self.assertRaises(ValueError):
            self.runq([(1, [packet()+(1,)])])
        for options in (dict(persistent=False), dict(napi_local=True), dict(threshold=513)):
            with self.assertRaises(ValueError):
                self.runq([], **options)


if __name__ == "__main__":
    unittest.main()
