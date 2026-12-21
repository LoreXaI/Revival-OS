# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from mem03.avoidance import copy_cost, replay, summarize
from mem03.model import PathCost

GOOD = dict(healthy=True, no_reshape=True, stripe_cached=False,
            member_usable=True, badblock=False, read_ok=True)


def req(*parts, start=0, size=8, previous=128):
    return dict(request_id="r", sector=start, sectors=size, chunk=128,
                previous=previous, conditions=parts)


class Routing(unittest.TestCase):
    def test_six_chunks_no_copy(self):
        rows = replay([req(*([GOOD]*6), size=768)])
        self.assertEqual([r["sector"] for r in rows], list(range(0,768,128)))
        self.assertEqual(summarize(rows)["range_B"],
                         dict(executed=0, avoided=393216, unknown=0))
        for row in rows:
            self.assertEqual(copy_cost(row, 50), dict(cpu_work_ns=0, engine_ns=0))

    def test_retry_not_an_observed_copy(self):
        for k, v in GOOD.items():
            for value in (None, not v):
                row, = replay([req(dict(GOOD, **{k:value}, biofill_seen=False))])
                self.assertEqual(row["status"], "unknown")
                self.assertIsNone(copy_cost(row, 50)["cpu_work_ns"])

    def test_previous_geometry(self):
        row, = replay([req(GOOD, size=16, start=56, previous=64)])
        self.assertEqual(row["reason"], "failed:in_chunk_boundary")

    def test_mixed_and_eligible(self):
        hit = dict(GOOD, stripe_cached=True, biofill_seen=True, read_ok=None)
        rows = replay([req(GOOD, hit, start=127, size=9)])
        self.assertEqual(summarize(rows)["range_B"],
                         dict(executed=4096, avoided=512, unknown=0))
        self.assertIsNone(copy_cost(rows[1], 50)["cpu_work_ns"])
        self.assertEqual(copy_cost(rows[1], 50, eligible=True)["cpu_work_ns"], 50)
        self.assertEqual(copy_cost(rows[1], 50, PathCost(5,20,3,7), eligible=True),
                         dict(cpu_work_ns=15, engine_ns=20))

    def test_incomplete_or_contradictory(self):
        for bad in ([req(GOOD),req(GOOD)], [req(GOOD,size=129)],
                    [req(dict(GOOD,biofill_seen=True))], [req(dict(healthy=1))],
                    [req(GOOD,start=-1)], [req(GOOD,previous=96)]):
            with self.assertRaises(ValueError):
                replay(bad)
