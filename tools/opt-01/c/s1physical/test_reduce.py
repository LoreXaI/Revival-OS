# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from reduce import NAMES, ORDERS, compare, parse


def example(tx=True):
    mode = "tx" if tx else "ram"
    lines = [f"S1V1 {mode} 49 100"]
    t = 0
    for r, order in enumerate(ORDERS[:2 if tx else 4]):
        for k, name in enumerate(order.split()):
            lines.append(f"ROW {r} {k} {name} 2 490000000 490000000 {t} {t+49} 2 1 1 0")
            t += 49
            if tx:
                lines.append("NS"+" 10000000"*49)
    lines.append(f"DONE {8 if tx else 16} 1000 2000 0")
    return ("\n".join(lines)+"\n").encode()


class TestReplay(unittest.TestCase):
    def setUp(self):
        self.ram = parse(example(False),"ram")
        self.tx = parse(example(),"tx")

    def decide(self):
        return compare(self.ram,self.tx)["numeric_assembly_shortlist"]

    def test_bad_receipts(self):
        b = example()
        for bad in [b"DRY "+b,b.replace(b" 49 100",b" 48 100"),b.replace(b"CTR",b"REF"),
                    b.replace(b"NS ",b"NS 1 "),b.replace(b"10000000 ",b"999 "),
                    b.split(b"DONE")[0],b+b,b.replace(b"2000 0",b"99999 0"),
                    b.replace(b" 0 49 ",b" 0 95 ")]:
            with self.subTest(case=bad[:60]), self.assertRaises(ValueError):
                parse(bad,"tx")

    def test_dry(self):
        self.assertEqual(len(parse(b"DRY "+example(),"tx",True)["rows"]),8)
        with self.assertRaises(ValueError):
            parse(example(),"tx",True)

    def test_selection(self):
        self.assertIsNone(self.decide())
        t=self.tx["rows"]
        t[3]["cpu"]=9.5
        self.assertIsNone(self.decide())
        t[4]["cpu"]=9.5
        self.assertEqual(self.decide(),"U8")
        t[2]["cpu"]=t[5]["cpu"]=9.55
        self.assertEqual(self.decide(),"U4")
        t[6]["cpu"]=11
        self.assertIsNone(self.decide())

    def test_guards(self):
        for key,value in (("p95",10.6),("maximum",11.1),("busy_ticks",52),("wall",10.3)):
            with self.subTest(metric=key):
                self.setUp()
                for row in self.tx["rows"]:
                    if row["name"]=="U4":
                        row["cpu"]=8
                        row[key]=value
                self.assertIsNone(self.decide())


if __name__=="__main__":
    unittest.main()
