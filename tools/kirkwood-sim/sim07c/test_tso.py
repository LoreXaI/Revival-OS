# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import tso


def bank():
    return {
        "name": "fixture",
        "stride": 97,
        "sample": [[64, 4]],
        "fill": [0, 0, 0, 100, 0, 0, 0, 0],
        "drain": [1],
        "totals": {
            "polls": 1,
            "xmit": 100,
            "peak": 80,
            "reclaim_locks": 1,
            "busy": 0,
            "drop": 0,
            "forced": 0,
            "map_tso_fail": 0,
            "map_head_fail": 0,
            "map_frag_fail": 0,
            "small": 0,
            "ie_tso": 100,
            "tso": 100,
            "map_head_ok": 0,
            "map_frag_ok": 0,
            "map_tso_ok": 2000,
            "segments": 2000,
            "coherent_reclaim": 2000,
            "descriptors": 4000,
            "tx_desc": 4000,
        },
    }


class TestTso(unittest.TestCase):
    def test_bounds_and_partitions(self):
        r = tso.bound(bank())
        self.assertEqual(r["max_segments"], 40)
        self.assertEqual(r["at_least_above16"], 17)
        for key, h in r["partitions"].items():
            self.assertEqual(sum(h.values()), 100)
            self.assertEqual(sum(int(k) * v for k, v in h.items()), 2000)
            if key != "None":
                self.assertEqual(h[key], 35)
            else:
                self.assertEqual(h, {"20": 100})

    def test_impossible(self):
        for k, value in (("tso", 10), ("tx_desc", 3999), ("peak", 32), ("forced", 1)):
            b = bank()
            b["totals"][k] = value
            with self.assertRaises(ValueError):
                tso.bound(b)
        b = bank()
        b["sample"] = [[64, 3]]
        with self.assertRaisesRegex(ValueError, "poll"):
            tso.bound(b)

    def test_ranges(self):
        unit = (1 << 20) + 136
        total = unit * 49
        edge = unit * 46
        peer = {
            "acks": [
                0,
                edge,
                edge,
                edge + 15 * 1448,
                edge + 31 * 1448,
                total,
                total + 1,
            ],
            "spans": [[i * unit, (i + 1) * unit] for i in range(49)],
            "unique_B": total,
            "payload_B": {str(unit): 49},
            "gso": {"0": 49},
        }
        result = tso.ack_steps(peer)
        self.assertEqual(result["per_read"][46]["mss15"], 1)
        self.assertEqual(result["per_read"][46]["mss16"], 1)
        self.assertEqual(result["by_group_B"]["unchanged"], {"0": 1})
        self.assertEqual(result["by_group_B"]["fin"], {"1": 1})
        self.assertEqual(sum(result["by_group_B"]["outside"].values()), 2)
        peer["acks"][2] -= 1
        with self.assertRaisesRegex(ValueError, "ACK regression"):
            tso.ack_steps(peer)
