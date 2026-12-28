# SPDX-License-Identifier: GPL-3.0-or-later
"""Public checks for the MEM-04 archive reduction."""

import hashlib
import json
import unittest
from pathlib import Path

from . import memory


class MemoryTest(unittest.TestCase):
    def test_ring(self):
        default = memory.ring()
        self.assertEqual(
            (default["logical_B"], default["stop"], default["wake"]),
            (391 * 1024, 295, 147),
        )
        self.assertEqual(default["rx_overlap_dma_B"], 192 * 1024)
        self.assertEqual(memory.ring(256, 1024)["logical_B"], 2 * default["logical_B"])
        self.assertEqual(memory.ring(tx=434)["stop"], 217)
        for args in [(128, 433), (4097, 512), (0, 512), (128, 4097)]:
            with self.assertRaises(ValueError):
                memory.ring(*args)

    def test_units_missing_and_duplicates(self):
        text = "MemTotal: 514616 kB\nMemFree: 5852 kB\nMemAvailable: 476752 kB\n"
        r = memory.meminfo(text)
        self.assertNotIn("Slab", r)
        self.assertEqual(r["MemFree"], 5852)
        for bad in (text + "MemFree: 52 kB", text.replace("476752", "999999")):
            with self.assertRaises(ValueError):
                memory.meminfo(bad)

    def test_worker_must_be_continuous(self):
        rows = [
            {
                "nas": {
                    "marker": m,
                    "worker": {"pid": 1, "start": i, "hwm_kib": 101, "rss_kib": 100},
                    "tcp": {"total_retrans": i},
                }
            }
            for i, m in enumerate(("first", "last"))
        ]
        with self.assertRaises(ValueError):
            memory.worker(rows)
        rows[1]["nas"]["worker"]["start"] = 0
        self.assertEqual(memory.worker(rows)["retrans"], 1)

    def test_matched_effect(self):
        def row(on):
            return {
                "on": on,
                "latencies_ns": [99] if on else [],
                "busy_ns": 3 - int(on),
                "elapsed_ns": 1,
                "worker_ns": 0,
                "gap45_ns": 1 + int(on),
            }

        result = memory.paired_dash([row(True), row(False), row(False), row(True)] * 2)
        self.assertEqual([x["busy_ns"] for x in result["on_minus_off"]], [-1] * 4)
        with self.assertRaises(ValueError):
            memory.paired_dash([row(True)] * 8)

    def test_published(self):
        paths = list((memory.EVIDENCE.parent / "mem04").glob("*/memory.json"))
        if not paths:
            self.skipTest("Extract not yet published")
        check_extract(self, paths[0])


def check_extract(test, path: Path):
    test.assertEqual(
        hashlib.sha256(path.read_bytes()).hexdigest(),
        "aa4b801bb3a7fc3fdb71f444ee71059546be6298555a516e9985319f67931380",
    )
    data = json.loads(path.read_bytes())
    summary = memory.report(data)
    test.assertEqual(summary["BUS01"]["rx"]["scans"], 2)
    test.assertEqual(summary["BUS01"]["disk"]["totals"]["pgscan_direct"], 1154)
    test.assertEqual(
        summary["series"]["MEM03-close"]["markers"]["idle"]["delta_KiB"],
        [-2032, -246, 1092],
    )
    test.assertEqual(summary["H3_P4"]["d-b2"]["retrans"], 526)
    test.assertEqual(summary["H3_P4"]["d-b2"]["delta_hwm_KiB"], 1088)
    test.assertEqual(summary["R4_94"]["2"]["n"], 40)
    test.assertIsNone(summary["guaranteed_margin_KiB"])
    test.assertFalse(summary["fit_allowed"])
    data["R4_94"][0]["position"] = 7
    with test.assertRaises(ValueError):
        memory.report(data)
