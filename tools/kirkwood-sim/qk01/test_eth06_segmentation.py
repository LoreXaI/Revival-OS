# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

if __package__:
    from .eth06 import segmentation as seg
else:
    from eth06 import segmentation as seg


class Segmentation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = seg.forecast()["cases"]

    def test_equal_writes(self):
        self.assertEqual(len(self.rows), 4)
        for row in self.rows:
            n = row["writes"]
            self.assertEqual(row["interval_ns"], {4:15625000, 8:7812500}[row["rate_MiB_s"]])
            self.assertEqual(n*row["interval_ns"], row["horizon_ns"])
            for p in row["variants"].values():
                self.assertEqual((p["delivered_B"], p["tx_frames"], p["acks"]),
                                 (65536*n, 46*n, 23*n))

    def test_skb_and_thresholds(self):
        self.assertEqual(seg.STOP, 295)
        for row in self.rows:
            for name, count in (("driver32", 2), ("driver8", 6), ("stack", 46)):
                p = row["variants"][name]
                self.assertEqual(p["tx_skb"], count*row["writes"])
                self.assertEqual(p["tx_desc"], (46 if name == "stack" else 92)*row["writes"])
                self.assertEqual(sum(p["synthetic_task_ns"].values()), p["contexts_ns"]["task"])
                self.assertTrue(all(v is None for v in p["unmeasured"].values()))
                self.assertLess(p["tx_peak_desc"], seg.STOP)
        with self.assertRaises(ValueError):
            seg.path(4, seg.HORIZONS[0], 101)

    def test_comparisons_and_sign(self):
        for row in self.rows:
            self.assertIsNone(row["B_minus_C_ns"])
            deltas = row["stack_minus_A_by_A_path"]
            self.assertEqual(deltas["stack"]["stack_minus_driver_ns"], 0)
            for name, d in deltas.items():
                n = row["variants"][name]["segments"]
                zero = d["break_even_net_extra_ns_per_segment"]
                self.assertAlmostEqual(d["stack_minus_driver_ns"] + n*zero, 0)
                for case in d["sensitivity"]:
                    self.assertAlmostEqual(case["stack_minus_driver_ns"],
                                           n*(case["net_extra_ns_per_segment"]-zero))
