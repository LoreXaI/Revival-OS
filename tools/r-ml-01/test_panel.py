import copy
import json
from pathlib import Path
import unittest

from context import geometry
import learn
from reduce import reduce_cell
from score import panels, select, contrast
from timing import compare

SAMPLES = Path(__file__).resolve().parents[2]/"wiki/docs/testing/evidence/r-ml-01/v1/samples.json"


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boots=json.loads(SAMPLES.read_text())
        cls.rows=panels(cls.boots)

    def test_hash(self):
        self.assertEqual(geometry()["first_collision"],[6,616])

    def test_tampering(self):
        g=self.boots[0]
        cell=g["cells"][0]
        for key in ("MAP","EDGE","B","C","MIX","GATES","JOB","STATES","YIELDS"):
            with self.subTest(key=key):
                bad=copy.deepcopy(cell)
                bad[key]=[]
                with self.assertRaises((ValueError,IndexError)):
                    reduce_cell(g["size"],bad)
        for key,i,j in [("GATES",0,5),("YIELDS",0,0),("MAP",1,5),("JOB",0,1)]:
            bad=copy.deepcopy(cell)
            bad[key][i][j]+=2
            with self.assertRaises(ValueError):
                reduce_cell(g["size"],bad)

    def test_no_test_feedback(self):
        ref=select(self.rows)
        noisy=[dict(r,app_ms=.01) if r["fold"]=="test" else r for r in self.rows]
        self.assertEqual(ref,select(noisy))
        with self.assertRaises(ValueError):
            panels(self.boots+self.boots[:1])

    def test_fixed(self):
        out=compare(self.boots)
        for r in self.rows:
            if r["mask"]==learn.R:
                f=out["R_fixed"][r["case"]+"/"+r["order"]]
                self.assertEqual(f["actual"],len(r["positions"]))
                self.assertEqual(f["zero"],f["zero_with_read"]+f["zero_without_read"])
                self.assertLessEqual(f["zero"],f["actual"])
                self.assertLessEqual(f["read"],f["actual"])
            if not r["mask"]:
                self.assertFalse(r["positions"])
            self.assertFalse(contrast(r,r)["passes"])

    def test_no_extrapolation(self):
        for x in range(32):
            # Core R and all seven restricted policies allow at most one yield.
            self.assertEqual((learn.R>>x)&1,int(bool((x&6) or not (x&1))))
            self.assertEqual((learn.EMPTY>>x)&1,int((x&7)==0))
            self.assertEqual((learn.READ>>x)&1,int(bool(x&8 and learn.R>>x&1)))


if __name__=="__main__":
    unittest.main()
