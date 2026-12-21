# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline regression against the public, anonymous evidence. No NAS required."""
from pathlib import Path
import tempfile
import unittest

from mem02.dma import intake, replay

ROOT = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/qk01"
PAIR = ROOT / "xor-v1/physical.json"


class PhysicalPair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = replay.report(ROOT)
        cls.table = replay.KernelTable(PAIR, "X1D")

    def test_scopes(self):
        r = self.report
        self.assertFalse(r["fit_allowed"])
        self.assertFalse(r["profile_update"])
        self.assertEqual(sum(r["h3"]["counts"].values()), 598)
        self.assertEqual([len(r["kernel"][p]) for p in intake.K5], [18, 18])
        self.assertEqual([r["coverage"][p]["success"] for p in intake.K5], [234, 168])
        self.assertEqual(len(r["coverage"]["X0D"]["excluded"]), 4)
        self.assertIsNone(r["geometry"]["cache_state"])
        self.assertIsNone(r["geometry"]["autonomous_dma_ns"])

    def test_all_rotations(self):
        for cells in self.report["kernel"].values():
            for cell in cells:
                faster = cell["op"] == "xor3" and cell["size_B"] >= 16384
                for deltas in cell["dma_minus_cpu_ns"].values():
                    self.assertEqual(len(deltas), 3)
                    self.assertTrue(all(d < 0 if faster else d > 0 for d in deltas))

    def test_unsupported(self):
        with self.assertRaises(KeyError):
            self.table.cost("xor3", 8192, "dma0")
        for spec in (dict(src=1), dict(dst=0), dict(qd=2), dict(reuse=False), dict(cache="warm")):
            with self.assertRaises(ValueError):
                self.table.cost("copy", 128, "dma1", **spec)
        with self.assertRaises(ValueError):
            replay.KernelTable(PAIR,"H3")
        with tempfile.TemporaryDirectory() as d:
            other = Path(d)/"other.json"
            other.write_bytes(PAIR.read_bytes().replace(b'"fit_allowed":false', b'"fit_allowed":true'))
            with self.assertRaises(ValueError):
                replay.KernelTable(other,"X0D")

    def test_no_double_count(self):
        t = self.table
        route = {"copy":"cpu", "xor3":"dma0"}
        r = t.replay([["copy",4096,2],["xor3",16384,3]], route=route)
        self.assertEqual(r["logical_input_B"], 4096*2+16384*9)
        self.assertEqual(r["logical_output_B"], 4096*2+16384*3)
        self.assertIsNone(r["system_cpu_ns"])
        self.assertIsNone(r["ddr_B"])
        self.assertEqual(r["source_kind"],"synthetic")
        for i, point in enumerate(t.cost("xor3",16384,"dma0")):
            self.assertAlmostEqual(sum(point["phases_ns"].values()), point["wall_ns"])
            self.assertAlmostEqual(r["wall_ns_by_rotation"]["routed"][i],
                                   3*point["wall_ns"]+2*t.cost("copy",4096,"cpu")[i]["wall_ns"])
        for jobs in ([], [["copy",128,0]], [["copy",128,True]]):
            with self.assertRaises(ValueError):
                t.replay(jobs)

    def test_no_false_overlap(self):
        rows = self.report["coexist"]
        self.assertEqual([r["with_tx_ns"]["xor"] for r in rows if r["mode"]=="cesa-xor"], [0]*3)
        self.assertEqual([r["triple_ns"] for r in rows if r["triple_ns"] is not None],
                         [352050105,45543710,17762715])
        self.assertEqual(replay.overlap((0,5), (5,8)), 0)

    def test_raid_boundaries(self):
        raid = self.report["raid"]
        self.assertIsNone(raid["X1D"]["diagnostic_off"])
        self.assertEqual(raid["X0D"]["total_completed"],0)
        self.assertEqual(raid["X1D"]["enabled_completed"],
                         dict(before_full=1024, full=48, partial=1, check=1024))
        self.assertEqual(raid["X1D"]["total_B"],2097*4096)
        with self.assertRaises(ValueError):
            intake.raid("TEARDOWN complete", "X1D")


if __name__ == "__main__":
    unittest.main()
