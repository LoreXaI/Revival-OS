# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from tools/kirkwood-sim with -m unittest mem04c.test_geometry."""

import importlib
import json
import sys
import unittest
from unittest.mock import patch

from mem04c import geometry as g


class GeometryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q = g.phy96()
        cls.results = g.report()

    def test_cold_dose(self):
        self.assertEqual(self.results, json.loads(json.dumps(self.results)))
        for key, n in zip(
            "ABCDEFGHIJKLM", (128, 64, 64, 32, 16, 32, 16, 32, 16, 32, 16, 32, 16)
        ):
            with self.subTest(key=key):
                row = self.results["cold_16MiB"][key]
                self.assertEqual(row["pages"], 4096)
                self.assertEqual(row["compact"]["commands"], n)
                self.assertEqual(row["dispersed"]["commands"], max(32, n))
                self.assertEqual(row["sym_dispersed"], {16: 48, 32: 64}.get(n, n))

    def test_readahead(self):
        self.assertEqual([g.initial(n, 32) for n in (1, 3, 5, 9)], [4, 8, 16, 32])
        self.assertEqual([g.following(n, 32) for n in (1, 2, 17)], [4, 4, 32])
        for k, expected in ((128, 32), (512, 128), (1024, 256), (8192, 320)):
            self.assertEqual(g.windows(self.q, k)[0][0], (0, expected))
        rows = self.results["cold_16MiB"]
        self.assertEqual(
            [rows[k]["peak_unconsumed_pages"] for k in "DFH"], [256, 128, 128]
        )

    def test_prefix(self):
        rows = self.results["guest_prefix_KiB"]
        for key, extra in zip("ABCDEFGHIJKLM", (128, 256, 256, 512, 1024) + (0,) * 8):
            full = self.results["cold_16MiB"][key]
            self.assertEqual(
                rows[key]["16384"]["compact"], full["compact"]["commands"] + bool(extra)
            )
            self.assertEqual(rows[key]["16384"]["submitted_KiB"], 16384 + extra)
            self.assertEqual(rows[key]["1024"]["abandoned_KiB"], extra)
        self.assertEqual(rows["V"], rows["D"])
        self.assertEqual(rows["T"], rows["F"])

    def test_prefetch(self):
        for size in (256, 512, 1024, 2048):
            limit = min(1280, size)
            spans, cost = g.windows(self.q, 128, "N", size, dose_kib=128)
            self.assertEqual(spans, [(0, limit // 4)])
            self.assertEqual(cost["explicit_used_pages"], 32)
            self.assertEqual(cost["abandoned_pages"], limit // 4 - 32)
            self.assertEqual(cost["amplification"], limit / 128)
            self.assertEqual(g.windows(self.q, 128, "N", size, warm=True)[0], [])
        overlap, metrics = g.windows(self.q, 128, "N", 512, cadence_kib=128)
        self.assertEqual(len(overlap), 125)
        self.assertEqual(metrics["pages"], 4096)
        self.assertEqual(metrics["calls"]["will"], 128)

    def test_layout(self):
        # Distinguish the three origins of the same physical sizes.
        for kw, why, bios in (
            (dict(lba_page=g.BARRIER - 128), "barrier", 1),
            (dict(run=1), "sg", 1),
            (dict(extent=128), "extent", 2),
        ):
            row = g.shape(self.q, [(0, 256)], **kw)
            self.assertEqual(row["ext4_bios"], bios)
            self.assertEqual(row["splits"], {why: 1})
            self.assertEqual(row["sizes_KiB"], {"512": 2})
        self.assertEqual(g.shape(self.q, [(0, 321)])["splits"], {"bytes": 1})
        self.assertEqual(
            g.shape(self.q, [(0, 257)], run=1)["splits"], {"bio_vec": 1, "sg": 1}
        )
        self.assertEqual(g.shape(self.q, [(0, 256)], run=2)["segments"], 136)
        self.assertEqual(g.shape(g.SYM, [(0, 256)])["eprd"], None)
        spans, _ = g.windows(self.q, 512, "R", offset=512, dose_kib=512)
        self.assertEqual(g.shape(self.q, spans, run=1)["commands"], 2)

    def test_dma_oracle(self):
        # Keep the older QK-01 package's top-level imports local to the test.
        with patch.dict(sys.modules, {"ram": importlib.import_module("qk01.ram")}):
            from qk01.mem02.storage.extract import eprds

            for residue in range(0, 65536, 4096):
                for length in (512, 4096, 65536, 1048576):
                    self.assertEqual(
                        g.eprds(65536 + residue, length), eprds(length, residue)
                    )

    def test_sched(self):
        counts = self.results["pair_exclusions"]
        for key in "ABCDEF":
            self.assertEqual(sum(counts[key].values()), 80)
            self.assertEqual(counts[key]["eligible" if key in "ACE" else "priority"], 7)
        self.assertEqual(g.eligibility(self.q, "A", in_scheduler=False), "visibility")
        self.assertEqual(g.eligibility(self.q, "C", no_merge=True), "policy")
        self.assertEqual(g.batch_window(256, 1, 20, 8, 59)["start_ms"], 500)
        self.assertEqual(g.batch_window(256, 1, 20, 16, 59)["start_ms"], 600)
        self.assertEqual(g.batch_window(256, 31, 20, 8, 59)["start_ms"], 750)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            g.windows(self.q, 128, "S", 512, cadence_kib=127)
        with self.assertRaises(ValueError):
            g.shape(self.q, [(0, -1)])
        with self.assertRaises(ValueError):
            g.windows(self.q, 128, dose_kib=16385)
