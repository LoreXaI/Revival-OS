"""Control the counterfactual and the prospective design independently of QD2."""
import unittest

from . import native, native_plan


class NativeTest(unittest.TestCase):
    def test_native_inputs(self):
        points = native.observations()
        self.assertEqual(len(points), 3)
        for p in points:
            self.assertTrue(42000 < p["scalar_ns"] < 51000)
            self.assertTrue(35000 < p["dma"]["wall_ns"] < 37000)
        n, y = native.historical()
        self.assertEqual([n["delta_ns"], y["delta_ns"]], [542210, 383080])
        self.assertEqual(n["submitted"], [None, None])
        self.assertEqual(y["submitted"], [0, 1024])

    def test_real_check(self):
        rows = native.native_check()
        self.assertEqual([r["busy_ticks"] for r in rows], [8]*4)
        self.assertEqual([r["multi_delta"] for r in rows],
                         [None, [1024, 1024, 4194304], None, [0, 0, 0]])
        self.assertEqual([r["bypass"] for r in rows], [0, 0, 1024, 1024])

    def test_wait_and_scan(self):
        for p in native.observations():
            def case(spin, scan=4000):
                return native.bounds(p, 150, 10, scan, 8000, 0, spin, 2048)
            free, busy, extra = case(0), case(100), case(0, 8000)
            self.assertGreater(free["device_overlap_budget_ns"], 0)
            self.assertEqual(busy["device_overlap_budget_ns"], 0)
            self.assertEqual(busy["dma_charged_ns"], busy["dma_serial_ns"])
            self.assertEqual(free["dma_serial_ns"], busy["dma_serial_ns"])
            self.assertEqual(free["native_units"], busy["native_units"])
            self.assertLess(busy["dma_units"], free["dma_units"])
            for name in ("native_ns", "dma_charged_ns", "dma_serial_ns"):
                self.assertEqual(extra[name] - free[name], 4000)

    def test_sensitivity(self):
        doc = native.evaluate()
        self.assertFalse(doc["fit_allowed"] or doc["promotion"])
        self.assertEqual(sum(r["scenarios"] for r in doc["sensitivity"]), 1296)
        for row in doc["sensitivity"]:
            self.assertLess(row["min_pct"], 0)
            self.assertGreater(row["max_pct"], 0)

    def test_plan(self):
        doc = native_plan.plan()
        self.assertFalse(doc["authorized"] or doc["candidate_change"] or doc["qd2"])
        rows = doc["primary"]["trials"]
        self.assertEqual(len(set(x["id"] for x in rows)), 8)
        for i in range(1, 5):
            pair = [r for r in rows if r["pair"] == i]
            self.assertEqual({r["arm"] for r in pair}, {"xor_blocks", "dma0_qd1"})
        self.assertEqual(sum(r["position"] for r in rows if r["arm"] == "xor_blocks"), 6)
        self.assertTrue(doc["md_confirmation"]["required"])


class Reader(unittest.TestCase):
    @staticmethod
    def cases():
        from .native_reader import command
        out = []
        for i, t in enumerate(native_plan.plan()["primary"]["trials"]):
            d = t["arm"] == "dma0_qd1"
            n = 2048 if d else 0
            x = dict(schema="xor-p-native-v1", seq=i+5, nvcsw=0, nivcsw=1, op="checkp", mode="dma0" if d else "cpu",
                     channel="dma0chan0" if d else "none", owner="f1060800.xor" if d else "none",
                     size_B=4096, slots=8, depth=1, stride_B=4288, pattern="reuse8",
                     src_offset=0, dst_offset=0, mapped_B=n*4*4288, held=False, sealed=False,
                     verified=True, error=0, bad_reqs=0, bad_bytes=0, first_req=0, first_byte=-1, completed=2048, reps=2048,
                     checked=2048, scanned_B=8388608, restored_B=8388608, logical_B=8388608,
                     issued=n, callbacks=n, maps=n*4, unmaps=n*4, cb_after_return=n,
                     start_ns=250000000, end_ns=350000000, stamp_ns=1, cpu_xor_ns=int(not d),
                     restore_ns=1, scan_ns=1, map_ns=n, prep_ns=n, submit_ns=n, unmap_ns=n,
                     drain_ns=n, submit_to_cb_ns=n, writer_ns=1000000, setup_ns=1, verify_ns=1)
            step = 900000 if d else 1000000
            times = list(range(step, 2210000000, step))
            r = dict(event="mem03-reader-v1", kind="physical", verified=True, code=0, reader_cpu_ns=2000000000,
                     status=0, write_errno=0, write_rc=len(command(t)), majflt=0, request_B=131072,
                     resident_B=8388608, begin_ns=0, end_ns=times[-1], units=len(times),
                     completed_ns=times, sample_start_ns=210000000, issue_ns=220000000,
                     stopped_ns=360000000, sample_end_ns=370000000)
            out.append(dict(id=t["id"], xor=x, reader=r, ticks=[0]*8, irq=[0, 0]))
        return out

    def test_paired(self):
        from .native_reader import reduce_series, source
        self.assertEqual(source().count(" checkp 4096 2048 00 reuse8 1"), 8)
        out = self.cases()
        result = reduce_series(out, 5)
        self.assertTrue(result["screen_passed"])
        self.assertFalse(result["promotion"])
        out[1]["xor"]["end_ns"] = 365000000
        out[1]["reader"]["stopped_ns"] = 368000000
        self.assertFalse(reduce_series(out, 5)["screen_passed"])

    def test_reject(self):
        from .native_reader import reduce_series
        for key, value in (("bad_reqs", 1), ("scanned_B", 4096), ("depth", 2),
                           ("callbacks", 2047), ("unmaps", 0), ("held", True),
                           ("owner", "none"), ("scan_ns", 0), ("cb_after_return", 2049)):
            records = self.cases()
            records[1]["xor"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                reduce_series(records, 5)
        samples = self.cases()
        with self.assertRaises(ValueError):
            reduce_series(samples[:-1], 5)
        samples[0]["reader"]["kind"] = "selftest"
        with self.assertRaises(ValueError):
            reduce_series(samples, 5)


class PhysicalReplay(unittest.TestCase):
    def test_native_p_01(self):
        import json
        import gzip
        from .native_reader import reduce_series

        base = native.ROOT.parent / "mem03-close"
        self.assertEqual(native_plan.plan(), json.loads((base / "v1/native-plan.json").read_bytes()))
        data = base / "native-v1"
        controls = json.loads((data / "controls.json").read_bytes())
        self.assertEqual([x["id"] for x in controls],
                         ["cpu-checkp", "cpu-badp", "dma0-checkp", "dma0-badp"])
        for seq, row in enumerate(controls, 1):
            x = row["xor"]
            self.assertEqual(x["seq"], seq)
            self.assertTrue(x["verified"] and not x["held"] and not x["error"])
            self.assertEqual(x["mode"] + "-" + x["op"], row["id"])
            self.assertEqual((x["checked"], x["scanned_B"]), (2048, 8388608))
            bad = 768 if seq % 2 == 0 else 0
            self.assertEqual((x["bad_reqs"], x["bad_bytes"]), (bad, bad))
            self.assertEqual(x["callbacks"], 2048 if seq > 2 else 0)
        series = json.loads(gzip.decompress((data / "reader.json.gz").read_bytes()))
        self.assertEqual(series["first_seq"], 5)
        report = reduce_series(**series)
        # Match the canonical string keys of the signed-off report.
        replay = json.loads(json.dumps(report, allow_nan=False))
        self.assertEqual(replay, json.loads((data / "result.json").read_bytes()))
        self.assertFalse(report["screen_passed"] or report["promotion"] or report["fit_allowed"])
        self.assertEqual([p["issues"] for p in report["pairs"]], [["progress", "parity"]]*4)
        self.assertAlmostEqual(report["median_pct"], -21.076631701631705)
        for row in report["rows"]:
            count = 2048 if row["arm"] == "dma0_qd1" else 0
            self.assertEqual(row["irq25_26"], [count, 0])
            self.assertEqual(row["pending"], count)
            self.assertEqual(row["writer_voluntary"], count)
