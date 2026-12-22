# SPDX-License-Identifier: GPL-2.0-or-later
"""Only synthetic sessions. No transport."""
from copy import deepcopy
import unittest

from . import compact


def fixture():
    rows = []
    for i, letter in enumerate("ABABBABAABBA"):
        step = 200 if letter == "A" else 195
        rows.append(dict(manifest_sha256=f"{i + 1:064x}", arm=letter, pair=i // 2 + 1,
                         boundaries=[dict(start_ns=10*j, end_ns=10*j+1, worker="w",
                                          user_ticks=step*j, system_ticks=0) for j in range(6)],
                         spans=[dict(start_ns=10*j+2, end_ns=10*j+9) for j in range(5)],
                         custody=True, service=True, worker_hz=100,
                         digests=[compact.deferred.ZERO] * 5))
    return rows


class TestCompact(unittest.TestCase):
    def test_exact(self):
        rows = fixture()
        out = compact.replay(rows)
        self.assertEqual(out["local_only"]["exact"]["numerator"], 1)
        self.assertEqual(out["stock_minus_direct"]["cumulative"]["ms_per_get"], [50] * 6)
        for row in rows:
            row["boundaries"] = deepcopy(rows[0]["boundaries"])
        self.assertEqual(compact.replay(rows)["local_only"]["exact"]["numerator"], 20)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            compact.replay(fixture()[:-1])
        for edit in (dict(digests=["0"*64]*5), dict(arm="B"), dict(custody=False),
                     dict(service=False), dict(manifest_sha256=f"{2:064x}"),
                     dict(worker_hz=1000)):
            rows = fixture()
            rows[0].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                compact.replay(rows)
