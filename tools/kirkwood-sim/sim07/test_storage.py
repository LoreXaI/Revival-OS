# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from .storage import PROFILES, historical_controls, storage_profile


class StorageTests(unittest.TestCase):
    def test_scopes_and_serialization(self):
        for name in PROFILES:
            profile = storage_profile(name)
            self.assertEqual(json.loads(json.dumps(profile, allow_nan=False)), profile)
            self.assertFalse(profile["fit_allowed"])
            for cost in (profile["read"], profile["background"]):
                self.assertGreaterEqual(min(cost.values()), 0)
                self.assertLessEqual(cost["completion_us"], cost["cpu_us"])
                self.assertLessEqual(cost["dma_us"], cost["wait_us"])
                self.assertLessEqual(cost["xor_overlap_us"], cost["xor_engine_us"])
        with self.assertRaises(ValueError):
            storage_profile("raid6")
        storage_profile("raid1")["read"]["cpu_us"] = -1
        self.assertGreater(storage_profile("raid1")["read"]["cpu_us"], 0)

    def test_qk_raid1_geometry(self):
        ram, idle, check, mixed = map(storage_profile,
                                      ("ram", "raid1", "raid1-check", "ram-raid1-check"))
        self.assertFalse(any(ram["read"].values()))
        self.assertEqual(ram["read"], idle["background"])
        self.assertEqual(mixed["read"], ram["read"])
        self.assertEqual(mixed["background"], check["background"])
        one, two = check["read"], check["background"]
        self.assertEqual(idle["read"], one)
        self.assertEqual((one["member_mib"], two["member_mib"]), (1, 2))
        self.assertEqual(two["dma_us"], 2 * one["dma_us"])
        self.assertEqual(two["xor_engine_us"], 0)
        # 8 * (250 us + 256 * 5 us) + 2 ms DMA + 8 * 3 us propagation
        self.assertEqual(one["wait_us"], 14264)
        self.assertAlmostEqual(one["cpu_us"], 49.92)
        # Parallel media plus shared FIFO. Never charge the sum of queue waits.
        self.assertAlmostEqual(two["cpu_us"] + two["wait_us"], 14563.92 + 1024)

    def test_dma_wait_vs_poll(self):
        a, b, poll = [storage_profile("raid5-" + arm)["background"]
                      for arm in ("qd1", "qd2", "poll")]
        self.assertEqual(a["xor_engine_us"], b["xor_engine_us"])
        self.assertEqual(a["cpu_us"], b["cpu_us"])
        self.assertGreater(b["xor_overlap_us"], 0)
        self.assertAlmostEqual(a["wait_us"] - b["wait_us"], b["xor_overlap_us"])
        self.assertAlmostEqual(poll["cpu_us"] - a["cpu_us"], a["xor_engine_us"])
        self.assertAlmostEqual(poll["cpu_us"] + poll["wait_us"], a["cpu_us"] + a["wait_us"])

    def test_no_xor_or_s1_credit_on_unchanged_path(self):
        native = storage_profile("raid5")
        self.assertEqual(native["background"]["member_mib"], 3)
        self.assertEqual(native["background"]["xor_engine_us"], 0)
        for arm in ("raid5-s1", "raid5-0011"):
            alternative = storage_profile(arm)
            self.assertEqual(native["read"], alternative["read"])
            self.assertEqual(native["background"], alternative["background"])

    def test_frozen_negative_controls(self):
        controls = historical_controls()
        self.assertFalse(controls["fit_allowed"])
        self.assertEqual(controls["s1_host_saved_B"], 50_521_072)
        self.assertEqual(len(controls["s1_aa_over_limits"]), 6)
        self.assertAlmostEqual(controls["x0d_qd1_vs_native_reader_delta_pct"], -21.08, places=2)
        gains = controls["x0d_qd2_vs_qd1_reader_delta_pct"]
        self.assertAlmostEqual(gains["16384"], 0.262, places=3)
        self.assertAlmostEqual(gains["262144"], 4.8265, places=4)
        self.assertEqual(controls["x1d_irq26"], [1024, 1024, 0, 0])
        self.assertEqual(controls["x1d_bypass"], [0, 1024])

    def test_calendar_projection(self):
        from .storage import storage_chain
        from .engine import Engine
        for name in PROFILES:
            for field in ("read", "background"):
                cost = storage_profile(name)[field]
                for mib in (1/16, 1, 8):
                    engine = Engine()
                    engine.launch("io", storage_chain(cost, mib), engine.stop)
                    if cost["member_mib"]:
                        cpu = engine.run()
                        self.assertEqual(sum(cpu.values()), round(cost["cpu_us"] * mib))
                        self.assertEqual(sum(engine.device.values()), round(cost["wait_us"] * mib))
                    else:
                        self.assertEqual(engine.now, 0)
