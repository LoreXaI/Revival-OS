from pathlib import Path
import os
import unittest

from retro import describe,compare,p95
from reduce import campaign,peak,decode,phases
from experiment import design


class Geometry(unittest.TestCase):
    def test_p95(self):
        self.assertEqual(p95(range(1,65)),61)
        self.assertEqual(p95(range(2,65)),61)
        self.assertEqual(describe(list(range(1,65)))["indices_top4"],[64,63,62,61])
        self.assertEqual(compare(list(range(2,66)),list(range(1,65)))["deletions8_positive"],57)

    def test_peak(self):
        self.assertEqual(peak([100,100,105,110],10),3)
        self.assertEqual(peak([100,110,120],10),1)
        self.assertEqual(peak([],10),0)

    def test_reverse(self):
        self.assertEqual(design("forward"),design("reverse")[::-1])


@unittest.skipUnless(os.getenv("OPT_PACING"),"private replay")
class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(os.environ["OPT_PACING"])
        cls.report=campaign(cls.root)
        cls.raw=decode((cls.root/"forward/00-REF/console").read_text())

    def test_matrix(self):
        self.assertEqual(len(self.report["boots"]),6)
        self.assertEqual(len(self.report["contrasts"]),48)
        self.assertEqual(sum("md" in r for b in self.report["boots"] for r in b["rows"]),42)

    def reject(self,prefix,pos,value):
        changed=self.raw.copy()
        idx=next(j for j,s in enumerate(changed) if s.startswith(prefix))
        fields=changed[idx].split()
        fields[pos]=str(value)
        changed[idx]=" ".join(fields)
        with self.assertRaises(ValueError):
            phases(changed,design("forward"))

    def test_count(self):
        self.reject("OBS ",2,1022)

    def test_clock(self):
        self.reject("PAIR ",1,0)

    def test_gate(self):
        self.reject("OBS ",6,1)

    def test_interval(self):
        self.reject("SL ",2,-1)

    def test_wrong_device(self):
        self.reject("B ",3,1)

    def test_shifted(self):
        with self.assertRaises(ValueError):
            phases(self.raw,design("reverse"))


if __name__=="__main__":
    unittest.main()
