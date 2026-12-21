# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from mem03.check_observed import pair


def fixture():
    return [dict(geometry="X1D-raid5-loop3-4096KiB-page4096", cpu_selected=cpu,
                 diagnostic=diag, clean=True, digest_ok=True, teardown=True, quiet=True,
                 isolated=True, mismatch=0, read_sectors=[7808]*3, written_sectors=[0]*3,
                 bypass=[int(diag)*step]*5+[(int(diag)+1)*step],
                 multi=[[n,n,n*4096] for n in (1024,1072,1072,1073,1073,2097-step)]
                 if diag else None)
            for cpu,step in ((False,0),(True,1024)) for diag in (False,True)]


class Witness(unittest.TestCase):
    def test_absence_is_not_zero(self):
        report = pair(fixture())
        self.assertTrue(report["full_contrast"])
        self.assertFalse(report["performance_eligible"])
        self.assertEqual([x["multi_completed"] for x in report["stages"]],[None,1024,None,0])
        self.assertEqual([x["dma_check"] for x in report["stages"]],
                         ["unknown","executed","unknown","avoided_by_0011"])

    def test_partial(self):
        rows = fixture()
        rows[-1]["bypass"][-1] -= 1
        self.assertFalse(pair(rows)["full_contrast"])
        self.assertEqual(pair(rows)["stages"][-1]["unresolved_pages"],1)

    def test_refusals(self):
        for i,k,v in ((2,"multi",[]),(1,"mismatch",1),(3,"quiet",False),
                      (1,"bypass",[0]*5+[1]),(3,"bypass",[1023]*5+[2047]),
                      (1,"read_sectors",[7808]*2+[7800]),(2,"written_sectors",[0,0,1]),
                      (1,"multi",[[False,0,0]]*6),(0,"teardown",False)):
            rows = fixture()
            rows[i][k] = v
            with self.subTest(field=k), self.assertRaises(ValueError):
                pair(rows)
