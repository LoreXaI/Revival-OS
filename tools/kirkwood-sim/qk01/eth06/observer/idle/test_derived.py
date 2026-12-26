# SPDX-License-Identifier: GPL-3.0-or-later
import json
from unittest import TestCase

from . import derived
from .test_phase_p4 import ROOT


def load(path):
    return json.loads((ROOT / path).read_bytes())


class Transfer(TestCase):
    def test_comparison(self):
        result = derived.replay(ROOT)
        self.assertEqual(result, load("p4-derived-v1/comparison.json"))
        self.assertEqual(result["minus_p3"]["tasks"], -1306)
        self.assertEqual(result["minus_original_center"]["cpu_pp"], -0.305566)
        self.assertFalse(result["scored"] or result["same_image"] or result["fit_allowed"])

    def test_reject_incompatible_inputs(self):
        row = load("p4-derived-v1/observation.json")
        p3 = load("web-storage-h3-v1/comparison.json")["observations"][-1]
        forecast = load("idle-phase-v1/p4-forecast.json")
        composition = load("reconnect-v1/composition.json")
        for key, value in (("p1_sha256", forecast["candidate"]), ("p3_observation_sha256", ""),
                           ("fit_allowed", True), ("zero_block_io_wakes_and_smart_attempts", False),
                           ("zero_nfs_rpc_and_procedures", False), ("duration_bounds_ns", [0, 0]),
                           ("busy_ticks", 0), ("protection_edges_ok", False), ("tasks", -1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                derived.compare({**row, key: value}, p3, forecast, composition)

    def test_resume_has_independent_timeline(self):
        wake = load("p4-derived-v1/recovery.json")
        idle = load("p4-derived-v1/observation.json")
        self.assertEqual(wake["idle_manifest_sha256"], idle["manifest_sha256"])
        self.assertGreater(wake["reads"][0]["start_s"], idle["storage_publication_uptime_s"][-1])
        self.assertEqual(wake["read_passed"], [0, 1])
        samples = wake["samples"]
        states = {s["publication_s"]: [m["power"] for m in s["members"]] for s in samples}
        self.assertEqual(list(states.values()), [["standby"] * 2, ["spinning", "unknown"],
                                                 ["spinning"] * 2])
        end = samples[-1]
        self.assertEqual([int(end["start_s"]) - m["smart_s"] for m in end["members"]],
                         wake["fresh_smart_age_s"])
        self.assertLess(end["end_s"] - wake["reads"][-1]["end_s"], 60)
