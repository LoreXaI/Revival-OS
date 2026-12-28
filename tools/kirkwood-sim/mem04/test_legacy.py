# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from . import legacy as m


class ReleaseAccounting(unittest.TestCase):
    def test_retirement_jump_and_wrap(self):
        self.assertEqual(m.pair(15, 31, 31)["ring_full"], 0)
        self.assertEqual(m.pair(15, 31, 32)["ring_full"], 14)
        self.assertEqual(m.pair(16, 31, 32)["ring_full"], 0)
        self.assertEqual(m.r2(33, [(0, [0] * 33), (1, [0] * 33)])["ring_full"], 0)

    def test_smallest_safe_immediate_capacity(self):
        self.assertEqual(m.pair(15, 64, 78)["ring_full"], 1)
        for n in range(1, 65):
            for k in range(1, 65):
                self.assertEqual(m.pair(n, k, 79)["map"], 0, (n, k))

    def test_bulk_changes_residual_and_number_of_calls(self):
        self.assertEqual(m.pair(15, 31, 32, 16)["rest_cache"], 2)
        self.assertEqual(m.pair(15, 31, 32, 64)["rest_cache"], 50)
        self.assertEqual(m.pair(15, 64, 32, 16)["bulk_requests"], 3)
        self.assertEqual(m.pair(15, 64, 32, 64)["bulk_requests"], 1)

    def test_ownership_under_shortage(self):
        item = m.r2(79, [(t, [100] * 64) for t in range(3)], limit=128)
        self.assertEqual(item["failures"], 3)
        self.assertEqual(item["drops"], 64)
        self.assertEqual(item["rest_pages"], item["rest_ptr"])
        self.assertEqual(item["map"], 0)
        self.assertEqual(item["rest_ptr"], 79)
        for polls in ([(0, [-1])], [(1, [0] * 65)], [(1, []), (1, [])]):
            with self.assertRaises(ValueError):
                m.r2(32, polls)

    def test_not_each_decrease_retracts_credit(self):
        reads = [{"acks": [[-1, 0, 64], [0, 16384, 48], [1, 16384, 47]]}]
        self.assertEqual(
            m.windows(reads, 10, True),
            {"transitions": 2, "field_decreases": 2, "retractions": 1},
        )
        self.assertEqual(m.windows(reads, 10, False)["transitions"], 1)

    def test_archive_replay(self):
        r = m.public(m.sources())
        p = r["returns"]
        self.assertEqual(
            (p["double_checks"], p["long_checks"], p["life_checks"]), (90, 220, 324)
        )
        together, apart = (p["equal_lifetime"][k] for k in ("together", "apart"))
        self.assertEqual((together["ring_full"], apart["ring_full"]), (49, 0))
        for k in ("packets", "reused", "sync_cpu", "sync_dev", "map", "drops"):
            self.assertEqual(together[k], apart[k])
        self.assertEqual(
            r["historical"]["within_read"],
            {"transitions": 2313, "field_decreases": 18, "retractions": 0},
        )

    def test_guard_does_not_use_rounded_costs(self):
        x = {
            "errors": [],
            "failures": 0,
            "drops": 0,
            "packets": 1,
            "bytes": 64,
            "peak_bytes": 0,
            "rest_bytes": 0,
            "middle": {"p95": 100007, "p99": 100007, "maximum": 100007, "rx": 100007},
        }
        y = dict(
            x,
            peak_bytes=524288,
            rest_bytes=393217,
            middle=dict(x["middle"], maximum=110008),
            exclude={"middle": ["rest_bytes", "maximum"]},
        )
        self.assertEqual(m.filters(y, x, "middle"), ["rest_bytes", "maximum"])
        y["exclude"]["middle"] = []
        with self.assertRaises(ValueError):
            m.filters(y, x, "middle")

    def test_private_if_available(self):
        if not (m.private_root() / "FILES.sha256").is_file():
            self.skipTest("private MEM-01 archive unavailable")
        r = m.report()
        self.assertEqual(r, json.loads(m.packed(r)))
        self.assertEqual(r["m1"]["cells"], 10440)
        h = r["hybrid"]
        self.assertEqual((h["cells"], h["executions"], h["checks"]), (10950, 9564, 17))
        self.assertEqual(
            h["modes"]["middle"]["wins"], {"R1": 40, "R2": 19, "R3C": 2, "R4": 10}
        )
        self.assertEqual(
            h["paired_middle"][0]["admission"], {"both": 18, "right": 12, "neither": 41}
        )
        self.assertEqual(h["paired_middle"][0]["wins"], 0)
