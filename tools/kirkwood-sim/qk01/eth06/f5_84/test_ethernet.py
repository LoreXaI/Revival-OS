# SPDX-License-Identifier: GPL-3.0-or-later
"""Physical counter provenance, model conservation and sensitivity controls."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from . import ethernet as e

ROOT = Path(__file__).resolve().parents[5] / "wiki/docs/testing/evidence/eth06"


class Ethernet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = e.report(ROOT)

    def test_pure_predictions(self):
        with patch.object(Path, "read_bytes", side_effect=AssertionError):
            forecast = e.forecast()
        self.assertEqual(self.result["predictions"], forecast)
        self.assertEqual(json.loads(json.dumps(self.result, allow_nan=False)), self.result)
        self.assertEqual(len(forecast["cases"]), 4)
        for case in forecast["cases"]:
            self.assertEqual(case["sockets"] * case["per_socket_MiB"], 32)
            self.assertEqual(case["sockets"] * case["per_socket_MiB_s"], 4)
            self.assertEqual(case["writes"], 512)
            self.assertEqual(case["burst_segments"], 23552)
            p = case["predictions"]
            if case["direction"] == "tx":
                self.assertEqual([p[k]["tx_skb"] for k in ("stack", "driver8", "driver32")],
                                 [23552, 3072, 1024])
                self.assertEqual(p["stack"]["tx_desc"], 23552)
                self.assertEqual(p["driver32"]["tx_desc"], 47104)
                self.assertGreater(p["driver32"]["repoll"], p["driver8"]["repoll"])
            else:
                self.assertEqual(p["poll16"]["rx_desc"], 23552)
                self.assertEqual(p["poll16"]["segments_per_group"], 9.2)
                if case["layout"] == "pair":
                    self.assertLess(p["poll16"]["irq"], p["poll16_half"]["irq"])

    def test_no_grouping_reproduces_legacy(self):
        for d in ("tx", "rx"):
            for name, flows in (("single", ((d, 4), ("idle", 0))),
                                ("dual", ((d, 2), (d, 2)))):
                prior = e.ports.simulate(flows, 83, e.BASE, e.HORIZON_NS)
                current = e.simulate(d, name, cap=1)
                self.assertEqual(current["cpu_drained_ns"], prior["drained"]["cpu_busy_ns"])
                self.assertEqual(current["dma_ns"], prior["drained"]["dma_ns"])
                for key, port in current["ports"].items():
                    for field in ("irq", "polls", "rx_desc", "tx_desc", "delivered_B"):
                        self.assertEqual(port[field], prior["ports"][key]["drained"][field])

    def test_one_clock_and_drain(self):
        for row in self.result["sensitivity"]:
            t = row["horizon_ns"] + row["drain_ns"]
            self.assertEqual(sum(row["context_ns"].values()), t)
            self.assertLessEqual(row["cpu_drained_ns"] + row["dma_ns"] -
                                 row["cpu_dma_overlap_ns"], t)
            self.assertLessEqual(row["cpu_busy_in_horizon_ns"], row["horizon_ns"])
            self.assertEqual(sum(p["delivered_B"] + p["lost_B"] for p in row["ports"].values()),
                             row["rate_MiB_s"] * e.MIB * row["horizon_ns"] // e.ports.SECOND)
            for port in row["ports"].values():
                self.assertEqual(port["rx_desc"], port["refill_ok"])
                self.assertLessEqual(port["repoll_rx64"], port["repoll"])
                if row["direction"] == "rx":
                    groups = port["rx_group_sizes"]
                    self.assertEqual(sum(int(k)*v for k, v in groups.items()), port["rx_desc"])
                    self.assertLessEqual(max(map(int, groups)), row["gro_cap"])

    def test_grouping_preserves_pre_gro_work(self):
        rows = [r for r in self.result["sensitivity"] if r["layout"] == "single" and
                r["direction"] == "rx" and r["variant"] in ("reference", "gro1", "gro32")]
        self.assertEqual(len(rows), 3)
        ports = [r["ports"]["GE0"] for r in rows]
        for field in ("delivered_B", "acks", "rx_desc", "refill_ok"):
            self.assertEqual(len({p[field] for p in ports}), 1)
        self.assertEqual(sorted(p["rx_groups"] for p in ports), [24, 40, 368])

    def test_origins(self):
        data = self.result["sources"]["windows"]
        self.assertEqual({k: len(v) for k, v in data.items()}, {"arm926": 20, "hw1": 10, "h3": 17})
        self.assertTrue(all(r["segments_per_ipv4_skb"] is None for r in data["h3"]))
        self.assertTrue(all(r["segments_per_ipv4_skb"] == 1
                            for r in data["arm926"] if not r["gro"]))
        self.assertFalse(any("83g" in r["session"] for r in data["h3"]))
        with patch.object(Path, "read_bytes", return_value=b"[]"):
            with self.assertRaisesRegex(ValueError, "evidence drift"):
                e._sources(ROOT)

    def test_bad_geometry(self):
        for options in (dict(cap=0), dict(rate=0), dict(phase=1),
                        dict(profile=e.replace(e.BASE, ack_every=0)),
                        dict(profile=e.replace(e.BASE, mss_B=1024))):
            with self.assertRaises(ValueError):
                e.simulate("rx", "dual", **options)
