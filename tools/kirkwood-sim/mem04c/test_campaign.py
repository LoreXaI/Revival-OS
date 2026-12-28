# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
from unittest import TestCase

from . import DATA, arm, contrast, physical, read


class Campaign(TestCase):
    def test_partial_or_wrong_order(self):
        for op in ("cut", "flip", "warm", "zero"):
            doc = read(DATA / "guest.json")
            rows = doc["boots"]["96"]["rows"]
            if op == "cut":
                rows.pop()
            elif op == "flip":
                rows.reverse()
            elif op == "warm":
                rows[0]["edges"][0]["pages"][1] = 1
            else:
                rows[0]["reads"][0]["MiB_ns"][0] = 0
            with self.assertRaises(ValueError):
                arm.report(doc)

    def test_no_import_of_guest_timing(self):
        d = read(DATA / "counters.json")
        result = physical.report(d)
        p = result["measured"]["full"]
        self.assertEqual(p["logical_MiB"], 1722.1875)
        self.assertEqual(p["physical_MiB"], 3445.3125)
        self.assertEqual(sum(m["merges"] for m in p["members"]), 26112)
        self.assertEqual(p["reads"], 29006)
        self.assertEqual(p["storage_irq"], 28998)
        self.assertEqual(result["smb"][-1]["tcp_nas"]["bytes_retrans"], 260 * 1448)
        altered = deepcopy(d)
        altered["samples"][4]["members"][1][2] += 1
        with self.assertRaises(ValueError):
            physical.report(altered)

    def test_support(self):
        for name in ("guest", "shifted"):
            d = arm.report(read(DATA / (name + ".json")))
            self.assertEqual(len(d["cache"]), 36)
            self.assertTrue(
                all(r["pairs"] == 6 for g in d["groups"].values() for r in g.values())
            )
            self.assertEqual(sum(contrast.whole(d["cache"])["saved_ticks"]), 52)
            for x in d["cache"]:
                self.assertEqual(x["hot_pages"] * 8 + x["more_sectors"], 49152)
            for keys in ("FHJL", "GIKM"):
                arrays = [d["groups"]["A"][k]["reads"] for k in keys]
                self.assertEqual(arrays[1:], arrays[:-1])

    def test_observer(self):
        d = arm.comparison(read(DATA / "control.json"))
        self.assertGreater(d["0"]["A"]["compare_ms"], 6 * d["4096"]["A"]["compare_ms"])
        self.assertLess(abs(d["0"]["E"]["rest_ms"] - d["0"]["A"]["rest_ms"]), 1)

    def test_credit(self):
        d = contrast.pressure()["G13_isolated_full_MSS"]
        for row in d:
            self.assertEqual(
                1448 * row["segments"] + row["tail_excluded_B"], row["batch_KiB"] * 1024
            )
            self.assertEqual(
                row["completion_ns"] is None, row["first_drop"] is not None
            )

    def test_micro(self):
        from . import bench

        v = read(DATA / "micro.json")
        for scenario, n in [("continuous", 75), ("yielding", 52)]:
            group = v[scenario]
            self.assertEqual(len(bench.summarize(group["raw"])), n)
            group["raw"]["host"][0][3] += 1
            with self.assertRaises(ValueError):
                bench.summarize(group["raw"])

    def test_tick_compensation(self):
        from . import bench

        v = bench.ticks(read(DATA / "guest.json"), read(DATA / "shifted.json"))
        for label, tot, paired in [
            ("legacy", 69, 40),
            ("original", 52, 44),
            ("shifted", 52, 34),
        ]:
            self.assertEqual(v[label]["summary"]["all"]["busy"], tot)
            self.assertEqual(v[label]["summary"]["matched"]["busy"], paired)
            for pair in v[label]["deltas"]:
                self.assertGreater(
                    min(pair[k] for k in ["busy", "process_ns", "wall_ns"]), 0
                )

    def test_correct_polarity_path(self):
        from . import page

        doc = read(DATA / "page.json")
        page.verify(doc)
        row = next(x for x in doc["rows"] if x["method"] == "bitmap")
        row["slots"]["reference"] = row["slots"]["__bitmap_equal"]
        row["slots"]["__bitmap_equal"] = 0
        with self.assertRaises(ValueError):
            page.verify(doc)
