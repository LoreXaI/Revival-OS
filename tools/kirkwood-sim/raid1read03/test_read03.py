# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest

from sim09.readahead import stream
from .__main__ import OUT, report
from .policy import Adaptive, CASES, Case, MIB, VARIANTS, alternatives, replay, stop_sweep


def trained():
    policy = Adaptive()
    for pos in range(32, 4193, 32):
        policy.issue(pos, 65536)
    return policy


class AdaptiveTests(unittest.TestCase):
    def test_existing_sim09(self):
        for stop in (4096, 4128, 4144, 36*MIB, 264*MIB):
            for name, step in (("REF", 32), ("GROW512", 128), ("GROW1024", 256)):
                case = Case(pages=stop)
                got = replay(name, case)
                old = stream(step, stop, case.eof)
                for key in ("first_page", "grants", "markers", "extra_kib"):
                    self.assertEqual(got[key], old[key], (name, stop, key))

    def test_early_stop_and_exposure(self):
        case = CASES["stop16+192KiB"]
        self.assertEqual([replay(arm, case)["extra_kib"]
                          for arm in ("REF", "GROW512", "ADAPTIVE")], [192, 576, 192])
        stats = stop_sweep()["steady"]
        self.assertEqual(stats["GROW512"]["mean_kib"], stats["ADAPTIVE"]["mean_kib"])
        self.assertGreater(stats["ADAPTIVE"]["worse_than_grow512"], 0)

    def test_cold_step_and_eof(self):
        a = trained()
        self.assertEqual((a.target, a.earned), (4256, True))
        for idx in range(4256, 4704, 64):
            self.assertEqual(a.issue(idx, 65536), 64)
        self.assertEqual(a.issue(4704, 4864), 128)
        self.assertEqual(a.issue(4832, 4991), 32)

    def test_restart_no_grant_on_rejected_marker(self):
        a = trained()
        for idx in (4288, 4256, 4304):
            self.assertEqual(a.issue(idx, 65536, valid=False), 32)
        for idx in range(4320, 4832, 32):
            self.assertEqual(a.issue(idx, 65536), 32)
        self.assertEqual(a.issue(4832, 65536), 64)
        self.assertTrue(a.warm)

    def test_thresholds(self):
        for shift, wait, warm in ((96, 200, True), (-96, 0, True), (97, 0, False),
                                  (-97, 0, False), (1, 201, False)):
            policy = trained()
            self.assertEqual(policy.issue(4256+shift, 65536, elapsed_ticks=wait), 32)
            self.assertEqual(policy.warm, warm)
        for reason in (dict(cap=32), dict(guarded=True)):
            policy = trained()
            self.assertEqual(policy.issue(4256, 65536, **reason), 32)
            self.assertFalse(policy.earned)
            self.assertEqual(policy.target, 0)

    def test_guard_and_eligibility(self):
        for scenario in ("small-file", "sparse-ranges", "stream-seek8MiB",
                         "NFS-N256-req64", "SMB-CTR-req256", "cap128",
                         "RAID-maintenance-or-external-veto"):
            self.assertEqual(replay("ADAPTIVE", CASES[scenario])["grants"], 0)
        self.assertEqual(replay("ADAPTIVE", CASES["cap256"])["useful512_pages"], 0)
        case = CASES["pressure"]
        self.assertGreaterEqual(replay("ADAPTIVE", case)["first_after_event_page"],
                                case.guard[1]+4160)
        self.assertLess(replay("ADAPTIVE-open", case)["first_after_event_page"],
                        case.guard[1]+128)
        for arm in VARIANTS:
            self.assertEqual(replay(arm, CASES["eof"])["extra_kib"], 0)
        self.assertEqual(alternatives()["conditional_ra_kib"]["raid1-4"], 128)
        self.assertGreater(alternatives()["conditional_ra_kib"]["raid6-4"], 128)

    def test_historical_discontinuity_and_nontransfer(self):
        result = report(json.loads((OUT/"inputs.json").read_bytes()))
        hist = result["guest_history"]
        self.assertEqual(hist["spans_reaching_pages"], {"512": 23, "1024": 12,
                                                        "4096": 0, "4160": 0})
        self.assertEqual(hist["spatial_resets"], {"64": 2, "96": 0})
        self.assertIsNone(hist["temporal_resets"])
        self.assertEqual(hist["sustained_grants_after_117"], 0)
        self.assertIsNone(result["background"]["combined_8_busy_pct"])
        for arm in result["physical_history"]["single"]["comparisons"]:
            self.assertLess(arm["delta"]["irq7042"], 0)
            self.assertGreater(arm["delta"]["NET_RX"], 0)
            self.assertGreater(arm["delta"]["step_p99_ns"], 0)
            self.assertLess(arm["delta"]["mib_s"], 0)
