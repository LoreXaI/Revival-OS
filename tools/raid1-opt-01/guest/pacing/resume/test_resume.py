from pathlib import Path
import copy
import os
import unittest

import drains
import launch
import ramp
import target
import publish


class TestGeometry(unittest.TestCase):
    def test_orders(self):
        for series in (launch,ramp,target):
            self.assertEqual(series.matrix("start"),series.matrix("return")[::-1])

    def test_percentile(self):
        self.assertEqual(drains.p95(range(1,65)),61)

    def test_pins(self):
        for name,(_,digest) in publish.PLANS.items():
            self.assertEqual(drains.base.sha(publish.HERE/name),digest)


@unittest.skipUnless(os.getenv("OPT_PACING"),"private archive")
class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(os.environ["OPT_PACING"])
        cls.data=publish.compact(root)
        lines=drains.decode((root/"target/startC4/console").read_text())
        cls.phase=lines[[i for i,l in enumerate(lines) if l.startswith("RUN ")][-1]:]

    def test_negative(self):
        for field,index,replacement in (("EVENTS ",1,"16385"),("OBS ",3,"0"),
                  ("DEC ",3,"8"),("PAIR ",1,"0"),("SL ",1,"3"),("END ",5,"0")):
            with self.subTest(field=field),self.assertRaises(ValueError):
                lines=self.phase.copy()
                i=next(i for i,s in enumerate(lines) if s.startswith(field))
                parts=lines[i].split()
                parts[index]=replacement
                lines[i]=" ".join(parts)
                drains.phase(lines,target.matrix("start")[-1],True)

    def test_invalid_post(self):
        with self.assertRaises(ValueError):
            drains.phase(self.phase,(*target.matrix("start")[-1][:-1],8),True)

    def test_series(self):
        rows=publish.summary(self.data)
        self.assertEqual(len(rows),156)
        self.assertEqual(sum(r["probe"] for r in rows),100)
        rr=[r for r in rows if r["series"]=="target" and r["post"]==9 and r["probe"]]
        self.assertEqual(sum(r["live"] for r in rr),97)
        self.assertEqual(sum(r["first_task"][1] for r in rr),53)
        self.assertEqual(sum(r["delivered"] for r in rr),66)

    def test_changed_interval(self):
        data=copy.deepcopy(self.data)
        data["series"]["grid"][0]["rows"][0]["intervals_ns"][0]+=10
        with self.assertRaises(ValueError):
            publish.summary(data)


if __name__=="__main__":
    unittest.main()
