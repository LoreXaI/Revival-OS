# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .igb import describe


class Controls(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(arm=k,manifest_sha256=str(i),app_ns=n,max_gap_ns=n,first_ns=n,
                        worker_ms=n,busy_ns=n) for i,(k,n) in enumerate(zip(
                        ("off-before","on","off-after"),(4,2,6)))]

    def test_signed(self):
        result=describe(self.rows)["app_ns"]
        self.assertEqual(result,dict(on_minus_control_midpoint=-3,control_drift=2,inside=False))

    def test_partial(self):
        with self.assertRaises(ValueError):
            describe(self.rows[:2])

    def test_reuse(self):
        self.rows[2]["manifest_sha256"]=self.rows[0]["manifest_sha256"]
        with self.assertRaises(ValueError):
            describe(self.rows)
