"""Cross-check accounting boundaries and controlled failure paths."""

import unittest

from .. import governor
from . import observed, pacing
from .__main__ import read
from .deadline import Deadline


class Tests(unittest.TestCase):
    def test_reference(self):
        for p, v in [
            ("native", "native"),
            ("smooth", "fine"),
            ("done", "proportional"),
        ]:
            e, w, t = pacing.simulate(p, wheel=p != "done")
            ref = governor.simulate(
                capacity=96,
                cap=32,
                array_sectors=1048448,
                wheel=p != "done",
                variant=v,
                sleep_ms=100 if p == "smooth" else 500,
            )
            self.assertEqual(
                (e, w, t),
                (ref["events"], ref["suspensions"], ref["summary"]["duration_us"]),
            )

    def test_wrap_and_cap(self):
        g = pacing.Gate()
        g.step(pacing.MASK - 1, 128, 32768, 8)
        prior = g.credit
        g.step(1, 256, 32768, 8)
        self.assertEqual(g.credit, prior + 3 * 32768 - 12800)
        g.step(10001, 256, 32768, 8)
        self.assertEqual(g.credit, 12 * 32768 + 12799)
        g.step(10002, 384, 1000, 8)
        self.assertEqual(g.credit, 0)
        with self.assertRaises(ValueError):
            g.step(10003, 385, 900, 8)

    def test_fraction(self):
        d = Deadline(200)
        self.assertEqual([d.update(0, n * 128, 32768) for n in (1, 2, 3)], [0, 0, 1])
        self.assertEqual(d.update(0, 384, 32768), 1)
        self.assertEqual(d.due, 11718750)
        self.assertEqual(d.update(10**7, 384, 32768), 0)
        self.assertEqual(d.due, 8 * 10**9)

    def test_batch_and_reset(self):
        d = Deadline(8, 10, 32)
        d.update(0, 128, 32768)
        d.update(5000000, 256, 32768)
        self.assertEqual(d.due, -8 * 32768)
        d.update(5000000, 384, 8192)
        self.assertEqual(d.due, 12800)
        d.count = 31
        self.assertEqual(d.update(6000000, 512, 8192), 1)
        self.assertEqual(d.count, 0)

    def test_cancel(self):
        for policy in [8, Deadline(8, 10, 32)]:
            e, _, end = pacing.simulate(
                policy, changes=((10000000, 8), (11000000, 32)), cancel=10200000
            )
            self.assertLessEqual(end, 10225000)
            self.assertLess(e[-1][0], 10200000)
        base = governor.simulate(
            capacity=96,
            cap=32,
            depth=4,
            variant="proportional",
            changes=((10000000, 8), (11000000, 32)),
            cancel_us=10200000,
        )
        self.assertGreater(base["summary"]["duration_us"], 39000000)

    def test_evidence(self):
        for bad in (b"", bytes(64)):
            with self.assertRaises(ValueError):
                observed.decode(bad, True, 32)
        raw = read("sessions")
        for k, r in raw.items():
            (row,) = r["rows"]
            if "mixed" in k:
                self.assertEqual(row["zero_matches"][0], 128)
                self.assertLess(row["writer_latest_vs_get_ns"], 0)
                self.assertEqual(row["md"]["possible_zero_exits_get"], 0)
            if k.endswith("deadline"):
                self.assertEqual(max(v[2] for v in row["md"]["returns"]), 64)
        raw["mixed-early-gate"]["rows"][0]["md"]["returns"][0][2] += 1
        with self.assertRaises(ValueError):
            observed.report(raw)

    def test_fractional_sector_and_wrap(self):
        from .sectors import Sectors

        a, b = pacing.Gate(), Sectors()
        for tick, work, rate in [
            (pacing.MASK, 128, 32768),
            (0, 256, 32768),
            (10, 384, 32768),
            (199, 512, 32768),
            (201, 640, 1024),
            (211, 640, 1024),
        ]:
            self.assertEqual(
                a.step(tick, work, rate, 8), b.update(tick * pacing.TICK, work, rate)
            )
            self.assertEqual(a.credit * 2, 100 * b.whole + b.remainder)

    def test_public_selection(self):
        self.assertEqual(read("pacing")["selected"], 8)
        d = read("deadline")
        self.assertEqual(d["specs"][d["selected"]], [8, 10, 32])
        self.assertEqual(read("sectors")["remainder_per_25_ticks"][-1], [64, 0])

    def test_equivalence_changing_limit(self):
        from random import Random

        from .sectors import Sectors

        rng = Random(808)
        gate, disc = pacing.Gate(), Sectors()
        tick, issued, delay = pacing.MASK - 100, 0, 0
        for _ in range(100000):
            tick = (tick + rng.choice([0, 1, 2, 7, 10, 63, 64, 10000])) & pacing.MASK
            if not delay:
                issued += 128
            limit = rng.choice([1000, 1024, 32768, 1000000, 33888, gate.limit or 8192])
            delay = gate.step(tick, issued, limit, 8)
            self.assertEqual(delay, disc.update(tick * pacing.TICK, issued, limit))
            self.assertEqual(2 * gate.credit, 100 * disc.whole + disc.remainder)
