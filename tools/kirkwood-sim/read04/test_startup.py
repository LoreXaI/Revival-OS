# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .startup import LONG_NS, cadence, history, nfs_row, peaks


class StartupTests(unittest.TestCase):
    def test_isolate_first_without_dropping_delay(self):
        step = [LONG_NS] + list(range(1, 265))
        answer = cadence([dict(step_ns=step), dict(step_ns=list(reversed(step)))])
        self.assertEqual((answer["n_first_long"], answer["n_rest_long"]), (1, 1))
        self.assertEqual(peaks(step)[0]["mib"], 1)
        self.assertEqual(peaks(list(reversed(step)))[0]["mib"], 265)
        self.assertEqual(peaks([10_000_000, LONG_NS])[0]["preceding_ms"], 10)

    def test_public_nfs_positions(self):
        rows = [nfs_row(kind, i, r) for kind, d in history().items() for i, r in enumerate(d["rows"])]
        self.assertEqual([r["peaks"][0]["mib"] for r in rows], [10, 8, 8]+[7]*9)
        self.assertTrue(all(not r["rpc_read"]["extra_transmissions"] and
                            not r["rpc_read"]["major_timeouts"] for r in rows))
        self.assertEqual([r["rd1"]["io_ms"] for r in rows[6:8]], [400, 410])
        # Two long client intervals need not equal two intervals of NAS iowait.
        self.assertEqual(rows[8]["iowait_ms"], 440)
        self.assertGreater(sum(p["ms"] for p in rows[8]["peaks"]), 860)
