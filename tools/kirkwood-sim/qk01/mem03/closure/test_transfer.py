# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression against public, anonymous evidence. No machine access."""
import json
from statistics import median
import unittest

from .transfer import biofill, md, probe, query, report


class Transfer(unittest.TestCase):
    def test_round_trip(self):
        matrix = report()
        self.assertEqual(matrix, json.loads(json.dumps(matrix, allow_nan=False)))
        self.assertFalse(matrix["fit_allowed"] or matrix["promotion"])
        for row in matrix["rows"] + matrix["exclusions"]:
            self.assertEqual(query(**row["query"]), row)
            self.assertIsNone(row["coefficient_ns"])
            self.assertFalse(row["fit_allowed"])
            self.assertTrue(row["reason"])
            if row["status"] == "supported":
                self.assertTrue(row["evidence"] and row["observation"])
        self.assertEqual({r["status"] for r in matrix["exclusions"]}, {"out_of_domain"})

    def test_legacy_reuse(self):
        g = probe("X1D", "dma1", 4096, family="v1")
        self.assertEqual(len(query(**g)["observation"]["ids"]), 3)
        for delta in (dict(src_mod128=0), dict(dst_mod128=65), dict(cache="hot"),
                      dict(reuse=False), dict(qd=2), dict(reader="128KiB-ring8MiB")):
            self.assertEqual(query(**dict(g, **delta))["status"], "out_of_domain")

    def test_conditional_keys(self):
        g = probe("X0D", "dma0", 16384, 2, reader=True)
        for delta in (dict(qd=True), dict(qd=4), dict(qd=2.0), dict(size_B=65536),
                      dict(slots=1), dict(src_offset=1), dict(dst_offset=1), dict(cache=None),
                      dict(operation="dma1"), dict(profile="H3"), dict(profile="X1D"),
                      dict(family="checkp"), dict(temperature="warm")):
            self.assertEqual(query(**dict(g, **delta))["status"], "out_of_domain")
        del g["cache"]
        self.assertEqual(query(**g)["status"], "out_of_domain")

    def test_observed_depth_is_specific_to_reader(self):
        for size in (16384, 262144):
            g = probe("X0D", "dma0", size, 2, reader=True)
            concurrent = query(**g)["observation"]
            self.assertTrue(all(v > 0 for v in concurrent["waves_both"]))
            self.assertEqual(len(concurrent["reader_B_500ms"]), 3)
            qd1 = query(**dict(g, qd=1))["observation"]
            self.assertEqual(qd1["waves_both"], [0]*3)
            alone = query(**dict(g, reader="none"))["observation"]
            self.assertNotIn("reader_B_500ms", alone)
        self.assertEqual(query(**probe("X0D", "dma0", 4096, 2, reader=True))["status"], "unmeasured")

    def test_different_cpu_paths(self):
        self.assertEqual(query(**probe("X0D", "scalar", 4096, reader=True))["status"], "unmeasured")
        self.assertEqual(query(**probe("X0D", "scalar", 4096))["status"], "supported")
        g = probe("X0D", "xor_blocks", 4096, family="checkp", reader=True)
        native = query(**g)
        self.assertIn("do_3", native["reason"])
        for delta in (dict(operation="scalar"), dict(qd=2), dict(scan_B=0),
                      dict(restore_B=0), dict(reader="none"), dict(operation="dma0"),
                      dict(profile="X1D"), dict(routine="do_2")):
            self.assertEqual(query(**dict(g, **delta))["status"], "out_of_domain")
        dev = query(**probe("X0D", "dma0", 4096, family="checkp", reader=True))
        units = "reader_B_500ms"
        pairs = zip(native["observation"][units], dev["observation"][units], strict=True)
        self.assertAlmostEqual(median(100*(b-a)/a for a, b in pairs), -21.076631701631705)

    def test_md_stages(self):
        for phase, count in (("full_write", 48), ("partial_write", 1), ("check_p", 1024)):
            g = md("X1D", phase)
            self.assertIsNone(query(**g)["observation"]["multi"])
            self.assertEqual(query(**dict(g, diagnostic=True))["observation"]["multi"], count)
            self.assertEqual(query(**dict(g, profile="X0D", diagnostic=True))["observation"]["multi"], 0)
        check = query(**md("X1D", "check_p"))["observation"]
        self.assertEqual(check["logical_pages"] * 8, 8192)
        self.assertEqual(check["read_sectors_per_member"], 7808)

    def test_avoided_dma_is_not_avoided_check(self):
        d = md("X1D", "check_p_dma", selector="0011-on", diagnostic=True)
        self.assertEqual(query(**d)["status"], "avoided")
        self.assertEqual(query(**dict(d, selector="0011-off"))["observation"]["multi"], 1024)
        self.assertEqual(query(**dict(d, diagnostic=False))["status"], "unmeasured")
        r = query(**dict(d, operation="check_p"))
        self.assertEqual(r["status"], "supported")
        self.assertEqual(r["observation"]["bypasses"], 1024)
        self.assertGreater(r["observation"]["check_ns"], 0)
        self.assertEqual(query(**md("H3", "check_p_dma"))["status"], "avoided")
        self.assertEqual(query(**md("H3", "check_p"))["status"], "unmeasured")

    def test_no_transfer_to_recovery(self):
        for profile in ("X0D", "X1D"):
            self.assertEqual(query(**md(profile, "reconstruct"))["status"], "unmeasured")
            self.assertEqual(query(**md(profile, "repair"))["status"], "unmeasured")
        g = md("X1D", "check_p")
        for delta in (dict(chunk_B=32768), dict(level=6), dict(members=4), dict(degraded=True),
                      dict(page_B=65536), dict(backing="7042"), dict(layout=1)):
            self.assertEqual(query(**dict(g, **delta))["status"], "out_of_domain")

    def test_no_implicit_copy_cost(self):
        direct = dict(healthy=True, no_reshape=True, stripe_cached=False, member_usable=True,
                      badblock=False, read_ok=True)
        rows = biofill("X1D", request_id="read", sector=120, sectors=144, chunk=128, previous=128,
                       conditions=[direct, {}, dict(read_ok=False, biofill_seen=True)])
        self.assertEqual([r["status"] for r in rows], ["avoided", "unknown", "executed"])
        self.assertTrue(all(r["coefficient_ns"] is None for r in rows))

    def test_lookup_not_mutable(self):
        key = md("X1D", "check_p", diagnostic=True)
        query(**key)["observation"]["multi"] = 0
        self.assertEqual(query(**key)["observation"]["multi"], 1024)
