# SPDX-License-Identifier: GPL-3.0-or-later
"""Negative and positive controls on the file reader. Never open external media."""

from dataclasses import replace
from unittest import TestCase

from .model import Case, M, run
from .suite import compare


class MechanicalRead(TestCase):
    def test_domains(self):
        for arg in (
            {"rates": (80,)},
            {"rates": (80,) * 5},
            {"qd": 0},
            {"qd": 32},
            {"policy": "unknown"},
            {"window": 0},
            {"region": 129},
            {"bus": 0},
            {"seek_ms": -1},
            {"memory": 1},
            {"size": M, "stop": 2 * M},
        ):
            with self.subTest(arg=arg), self.assertRaises(ValueError):
                run(Case(**arg))

    def test_timeline(self):
        trace = []
        c = Case(
            size=70 * M,
            origin=196,
            extent=5 * M,
            gap=512,
            region=2 * M,
            rates=(70, 64, 80),
        )
        r = run(c, trace)
        expected = 0
        head = [0] * 3
        last = 0
        for io in trace:
            self.assertEqual(io.offset, expected)
            self.assertLessEqual(io.issue, io.start)
            self.assertLessEqual(head[io.disk], io.start)
            self.assertLess(io.start, io.media_end)
            self.assertLessEqual(io.media_end, io.done)
            self.assertLessEqual(max(io.done, last), io.consume)
            self.assertEqual(io.lba // (64 * M), (io.lba + io.length - 1) // (64 * M))
            self.assertEqual(io.disk, (io.lba // c.region) % 3)
            expected += io.length
            head[io.disk] = io.media_end
            last = io.consume
        self.assertEqual(last, r["end_ns"])
        self.assertEqual(expected, c.size)
        self.assertEqual(sum(r["sectors"]), 2 * c.size)
        self.assertLessEqual(max(r["tags"]), c.qd)
        self.assertLessEqual(r["ahead_KiB"], c.window)
        self.assertEqual(
            r["cpu_ns"],
            sum(r[k + "_ns"] for k in ("worker", "control", "irq", "deferred")),
        )

    def test_capped_and_stopped(self):
        trace = []
        r = run(
            Case(size=24 * M, stop=3716, window=8192, memory=4096, demand=1024), trace
        )
        self.assertLessEqual(r["ahead_KiB"], M)
        self.assertGreater(r["drain_ns"], 0)
        self.assertTrue(any(io.consume == 0 and io.done for io in trace))
        self.assertEqual(sum(r["sectors"]), 2 * (3716 + r["waste_KiB"]))
        self.assertLessEqual(r["waste_KiB"], M)
        self.assertEqual(max(t.done for t in trace), r["end_ns"] + r["drain_ns"])

    def test_warm_and_aggregate(self):
        a = Case(size=12 * M, window=M, policy="single")
        small = run(a)
        big = run(replace(a, request=256))
        warm = run(replace(a, warm=True))
        self.assertEqual(small["irq_count"], 2 * big["irq_count"])
        self.assertEqual(small["sectors"], big["sectors"])
        self.assertEqual(small["overlap_ppm"], 0)
        self.assertEqual(warm["irq_count"], 0)
        self.assertEqual(warm["worker_ns"], warm["cpu_ns"])
        self.assertEqual(sum(warm["sectors"]), 0)

    def test_pressure_and_slow(self):
        a = Case(size=32 * M, pressure_after=8 * M)
        self.assertGreater(run(a)["shrink_ns"], 0)
        native = run(replace(a, window=M, policy="single"))
        self.assertEqual(native, run(replace(a, blocked=True)))
        self.assertEqual(
            run(replace(a, policy="target", reader=13)),
            run(replace(a, window=M, policy="single", reader=13)),
        )

    def test_fragment_alias(self):
        c = Case(size=64 * M, extent=4 * M, gap=4 * M)
        r = run(c)
        self.assertEqual(r["sectors"][1], 0)
        self.assertGreater(run(replace(c, policy="logical"))["overlap_ppm"], 0)

    def test_frozen_direction(self):
        c = Case()
        native = run(replace(c, window=M, policy="single"))
        small = run(replace(c, region=128))
        large = run(replace(c, region=16 * M, window=M))
        candidate = run(c)
        self.assertLess(small["MiB_s"], native["MiB_s"])
        self.assertGreater(small["overlap_ppm"], candidate["overlap_ppm"])
        self.assertLess(large["overlap_ppm"], 150000)
        self.assertFalse(compare(native, candidate)["miss"])
        self.assertAlmostEqual(candidate["MiB_s"], 109.2833, places=3)

    def test_interactive_and_stream(self):
        c = Case(background="probe")
        native = run(replace(c, window=M, policy="single"))
        r = run(c)
        self.assertEqual(r["rival_n"], 16)
        self.assertIn("rival", compare(native, r)["miss"])
        self.assertLess(
            run(replace(c, priority=True))["rival_p95_ns"], r["rival_p95_ns"]
        )
        self.assertEqual(run(replace(c, policy="target")), native)
