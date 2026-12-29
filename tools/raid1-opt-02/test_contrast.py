from contrast import compare
import unittest
from copy import deepcopy
import json
from pathlib import Path


class Contrast(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[2]/"wiki/docs/testing/evidence/raid1-opt-02"
        self.ref = json.loads((path/"v2/ref-solo-01.json").read_bytes())
        self.arm = json.loads((path/"v3/ldmia-solo-01.json").read_bytes())

    def test_overlap_without_whole_interval(self):
        result = compare(self.ref,self.arm)
        self.assertEqual(result["common_MiB"],154.0625)
        self.assertEqual(result["interior"],[None,None])
        self.assertIsNone(result["same_region"])

    def test_same_boundaries(self):
        second = deepcopy(self.arm)
        second["parent_sha256"] = "0"*64
        result = compare(self.arm,second)
        self.assertEqual(len(result["matching_KiB"]),9)
        self.assertAlmostEqual(result["same_region"][0]["MiB_s"],self.arm["total"]["rate_MiB_s"])

    def test_corrupt(self):
        with self.assertRaises(ValueError):
            compare(self.ref,self.ref)
        self.arm["intervals"][2]["progress_KiB"][1]+=64
        with self.assertRaises(ValueError):
            compare(self.ref,self.arm)
