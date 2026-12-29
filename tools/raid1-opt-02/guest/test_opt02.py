"""Synthetic negative controls for guest reduction. No guest launch."""
import unittest
from report import audit, phases, cases, l
from audit import KEYS


def sample():
    trace = ["AVAIL before 210000","AVAIL during 70000","AVAIL after 208000"]
    for i,name in enumerate(("normal","load","refuse","partial","repair","after","repeat")):
        row = dict.fromkeys(KEYS, 0)
        row.update(cycle=i+9,private=1,closed=1,taken=1023,returned=1023,fast=1023,
                   attempts=64,built=64,destroyed=64,pages=4096,put=4096,initial=64,floor=33)
        if name in ("refuse","repair"):
            row.update(initial=32,attempts=1055,built=1055,destroyed=1055,pages=67520,put=67520,
                       fast=0,floor=4294967295,fault=int(name=="refuse"))
        if name=="partial":
            row.update(initial=36,built=63,destroyed=63,pages=4037,put=4037,fast=996,floor=32,fault=1)
        trace.append("BOOK "+name+" "+",".join(str(row[k]) for k in KEYS))
    return trace+["/tmp/load/block: OK","AUDIT-PASS"]


def bad_counter(which, field, value):
    data=sample()
    for i,line in enumerate(data):
        if line.startswith("BOOK "+which+" "):
            key,name,counts=line.split()
            nums=counts.split(",")
            nums[KEYS.index(field)]=str(value)
            data[i]=" ".join([key,name,",".join(nums)])
    return data


class TestReduction(unittest.TestCase):
    def test_orders(self):
        tags=[tag for tag,_,_ in cases("perf")]
        self.assertEqual(tags,list(l.PROFILES)+list(reversed(l.PROFILES)))
        self.assertEqual(sum(len(cases(g)) for g in ("functional","fault0","fault1",
                         "compat","writer","services","direct","audit","perf")),54)

    def test_native(self):
        self.assertEqual(l.parts("C4-R"),("R","C4"))
        self.assertEqual(l.parts("LDMIA-U"),("native","U"))
        self.assertEqual(l.parts("LDMIA-R-U"),("R","U"))
        self.assertEqual(l.parts("LDMIA-R"),("R","LDMIA"))

    def test_balanced(self):
        self.assertEqual(audit(sample())["cycles"]["load"]["pages"],4096)

    def test_reject(self):
        for fault in (("normal","closed",0),("load","refbad",1),("load","cycle",999),
                      ("partial","put",4036),("partial","floor",31),("partial","fault",0),
                      ("repeat","returned",1022),("repair","fast",1),("refuse","initial",64),
                      ("after","destroyed",65)):
            with self.subTest(fault=fault), self.assertRaises((ValueError,RuntimeError,AssertionError)):
                audit(bad_counter(*fault))

    def test_no_checksum(self):
        with self.assertRaises((ValueError,RuntimeError,AssertionError)):
            audit(sample()[:-2]+["AUDIT-PASS"])

    def test_reject_partial_phase(self):
        with self.assertRaises((ValueError,RuntimeError,AssertionError)):
            phases(["BEGIN check 130944"])


if __name__ == "__main__":
    unittest.main()
