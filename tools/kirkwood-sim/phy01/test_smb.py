# SPDX-License-Identifier: GPL-3.0-or-later
"""Test projections without consuming any new measurements."""
import json
import unittest
from .smb import PUBLIC, contrast, derived, split


class TestABBA(unittest.TestCase):
    def setUp(self):
        old = PUBLIC.parents[1]/"eth06/live-92-v1/physical.json"
        self.rows = json.loads(old.read_bytes())["admitted"]

    def test_matched(self):
        left,right = contrast(self.rows)
        self.assertEqual(left["slots"], ["a8","b1"])
        self.assertEqual(right["slots"], ["a2","b2"])
        self.assertTrue(left["no_long_gap"] and right["no_long_gap"])
        details = derived(self.rows)
        self.assertEqual(details[2]["longest"]["read"], 42)
        self.assertEqual(details[2]["family"], 36)
        self.assertNotIn("recurrence", details[0])

    def test_inverse(self):
        rows = [self.rows[i] for i in (1, 0, 3, 2)]
        self.assertEqual(contrast(rows, inverse=True), contrast(self.rows))
        with self.assertRaises(ValueError):
            contrast(rows)
        with self.assertRaises(ValueError):
            contrast(self.rows, inverse=True)

    def test_no_replacement(self):
        with self.assertRaises(ValueError):
            contrast(self.rows[:3])
        self.rows[1]["trace_sha256"] = self.rows[2]["trace_sha256"]
        with self.assertRaises(ValueError):
            contrast(self.rows)

    def test_bad_geometry(self):
        self.rows[1]["peak_reads"] = 2
        with self.assertRaises(ValueError):
            contrast(self.rows)

    def test_uncovered_nanosecond(self):
        self.rows[0]["proxy"]["header_to_drain_ns"][0] += 1
        with self.assertRaises(ValueError):
            split(self.rows[0])


class TestPublished(unittest.TestCase):
    def test_smb_projection(self):
        path = PUBLIC.parent/"v2"/"smb.json"
        if not path.exists():
            self.skipTest("separate documentation checkout")
        data = json.loads(path.read_bytes())
        self.assertEqual(derived(data["rows"]), data["details"])
        self.assertEqual(data["stop"]["slot"], "a2")
        self.assertIsNone(data["paired"])
        with self.assertRaises(ValueError):
            contrast(data["rows"])


class Inverse(unittest.TestCase):
    def test_exact_slice(self):
        from .inverse import segment_count
        frames = [[0,"plain",6], [10,"transform",1448], [1514,"transform",1392]]
        self.assertEqual(segment_count(frames,10,2962,1448),
                         dict(wire_bytes=2952,frame_sizes=[(1448,1),(1504,1)],segments_by_frames=3))
        for lo,hi in ((9,2962),(11,1514),(10,2961),(0,2963)):
            with self.assertRaises(ValueError):
                segment_count(frames,lo,hi,1448)
        with self.assertRaises(ValueError):
            segment_count(frames[1:],10,2962,1448)

    def test_public_inverse(self):
        path = PUBLIC.parent/"resume-v1"/"report.json"
        if not path.exists():
            self.skipTest("separate documentation checkout")
        data = json.loads(path.read_bytes())
        rows = data["inverse"]["rows"]
        self.assertEqual(contrast(rows, inverse=True), data["inverse"]["paired"])
        self.assertEqual(json.loads(json.dumps(derived(rows))), data["inverse"]["details"])
        for t,r in zip(data["transport"], rows, strict=True):
            self.assertEqual(t["slot"], r["slot"])
            self.assertEqual(t["segments_by_frames"], sum(n*((b+t["mss"]-1)//t["mss"])
                                                         for b,n in t["frame_sizes"]))
            self.assertEqual(t["wire_bytes"], sum(b*n for b,n in t["frame_sizes"]))
            self.assertEqual(t["gap_segments"], r["tcp"]["nas"]["total_retrans"])
            self.assertEqual(t["long_between"], r["count_ge_500ms"]-(r["first_ns"]>=500000000))

    def test_scoring(self):
        from .reevaluate import score, ROOT
        if not (ROOT/"report.json").is_file():
            self.skipTest("separate documentation checkout")
        s = score()
        self.assertFalse(s["all_pass"])
        self.assertEqual(s["matched_contrasts"]["rate_pass"], [True,False])
        self.assertEqual([x["predicted_segments_minus_received"] for x in s["errors"]], [0,0,-3,-3])
