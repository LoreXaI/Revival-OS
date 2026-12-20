# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic BUS-01 reductions. No claim about the machine running the tests."""
import json
import unittest

if __package__:
    from .ram import cache_report as report, evidence
else:
    from ram import cache_report as report, evidence


def sample(step, start):
    argv = step["argv"]
    replica = int(argv[-1])
    if argv[0] == "chase":
        span = size = int(argv[1]) << 10
        src = dst = 0
        count, stride, useful = 1048576, 32, 4194304
        traffic = useful
        cpu = count * replica * (1 if size < 32768 else 3)
    else:
        size, src, dst = map(int, argv[1:4])
        span = 4194304
        stride = (size + 63) & ~63
        count = -(-8388608 // size)
        useful = count * size
        traffic = 2 * useful
        # The same additive cost yields a different ratio in each pair.
        cpu = useful * (replica + 1 + dst + src)
    wall = cpu + count
    return dict(schema="qk-cache-v1", operation=argv[0], replica=replica, seed=replica,
                size_B=size, span_B=span, src_offset=src, dst_offset=dst, stride_B=stride,
                accesses=count, logical_B=useful, traffic_B=traffic, start_ns=start,
                end_ns=start+wall, wall_ns=wall, cpu_start_ns=57, cpu_end_ns=57+cpu, cpu_ns=cpu,
                minflt=1, majflt=0, nvcsw=1, nivcsw=4, ns_per_access=round(wall/count, 6),
                verified=True)


class CacheReport(unittest.TestCase):
    def setUp(self):
        self.steps = report.plan()["steps"]
        self.rows = [sample(s, i * 10**9) for i, s in enumerate(self.steps)]

    def test_plan_and_transitions(self):
        self.assertEqual(len(self.rows), 78)
        self.assertEqual([self.steps[i]["argv"] for i in (0, 26, 52)],
                         [["chase","4","1"], ["chase","2048","2"], ["copy","4096","0","1","3"]])
        data = report.reduce(self.rows)
        self.assertFalse(data["fit_allowed"])
        self.assertIsNone(data["cache_levels"])
        self.assertIsNone(data["measured_dram_MiB_s"])
        self.assertEqual(evidence.reduce(evidence.compact("cache",self.rows)), data)
        self.assertEqual(len(data["chase"]), 11)
        self.assertEqual(len(data["adjacent"]), 10)
        pair = data["adjacent"][2]
        self.assertEqual((pair["from_KiB"], pair["to_KiB"]), (16, 32))
        self.assertEqual(pair["wall_ns_per_access"]["delta"]["by_replica"], [2, 4, 6])
        self.assertEqual(pair["cpu_ns_per_access"]["change_pct"]["median"], 200)
        self.assertEqual(data["chase"][0]["counters"]["minflt"], 3)

    def test_pooled_goodput_and_paired_alignment(self):
        data = report.reduce(self.rows)
        self.assertEqual(len(data["copy"]), 15)
        aligned, odd, both = data["copy"][3:6]
        self.assertEqual(aligned["size_B"], 1500)
        self.assertNotIn("vs_aligned", aligned)
        rates = aligned["useful_MiB_s"]
        self.assertAlmostEqual(rates["pooled"], (1e9/1048576) * 1500 / 4501)
        self.assertNotAlmostEqual(rates["pooled"], sum(rates["by_replica"])/3)
        cost = odd["vs_aligned"]["cpu_ns_per_B"]
        self.assertEqual(cost["delta"]["by_replica"], [1, 1, 1])
        self.assertEqual(cost["change_pct"]["by_replica"], [50, 100/3, 25])
        self.assertEqual(both["vs_aligned"]["cpu_ns_per_B"]["delta"]["median"], 2)
        self.assertLess(both["vs_aligned"]["useful_MiB_s"]["change_pct"]["median"], 0)

    def test_reject_bad_counter_or_identity(self):
        for key, value in [("cpu_ns", 1), ("ns_per_access", float("nan")), ("ns_per_access", 2.01),
                           ("majflt", 1), ("seed", True), ("stride_B", 64), ("start_ns", -1),
                           ("logical_B", 33554432), ("accesses", 12), ("verified", 1), ("extra", 0)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                report.validate(self.steps[0], dict(self.rows[0], **{key:value}))
        with self.assertRaises(ValueError):
            json.loads('{"replica":1,"replica":1}', object_pairs_hook=report.unique)

    def test_reject_clock_reversal_argument_change_or_missing_rows(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1],
                     [self.rows[1], self.rows[0], *self.rows[2:]]):
            with self.assertRaises(ValueError):
                report.reduce(rows)
        self.rows[1] = sample(self.steps[1], 0)
        with self.assertRaisesRegex(ValueError, "overlap"):
            report.reduce(self.rows)
        for key, value in [("src_offset", 1), ("dst_offset", 1), ("span_B", 8192),
                           ("traffic_B", 8388608), ("size_B", 61)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                report.validate(self.steps[11], dict(self.rows[11], **{key:value}))
