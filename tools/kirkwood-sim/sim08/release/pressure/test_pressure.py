import unittest

from ..__main__ import read
from .reduce import report


class PressureTests(unittest.TestCase):
    def test_s5_and_s7(self):
        cpu = read("cpu")
        self.assertEqual(len(cpu), 6)
        runs = report(cpu)["runs"]
        for phase in ["early", "late"]:
            off = runs[phase + "-off"]
            self.assertNotIn("by_site", off)
            for mode in ["on", "classes"]:
                row = runs[phase + "-" + mode]
                self.assertLessEqual(row["records"], 65535)
                for v in row["by_site"]:
                    self.assertLessEqual(v[3], v[2])
                for v in row["by_tick"].values():
                    self.assertEqual(v[0], sum(v[3:]))
                self.assertEqual("inside_ready" in row, mode == "classes")
                for _, definite, other, possible in row["prefix"]:
                    self.assertLessEqual(other, definite)
                    self.assertLessEqual(definite, possible)
