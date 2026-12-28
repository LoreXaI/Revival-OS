"""Replay and negative controls. Set RAID1_OPT_C to the private acquisition root."""
import csv
import json
import os
from pathlib import Path
import runpy
import unittest

from reduce import DEFAULT, matrix, observation, perf, receipt, reduce
from run import BASE, CASES, HERE


class Design(unittest.TestCase):
    def test_native_cases(self):
        src=BASE/"docs/evidence/v1.91-rc1/storage-concurrency-data/arm926-6.12.119.tsv"
        with src.open() as f:
            actual=[(r["case"].split("-")[0],int(r["disks"]),r["metadata"])
                    for r in csv.DictReader(f,delimiter="\t")]
        self.assertEqual(CASES,actual)

    def test_matrix(self):
        self.assertEqual(sum(len(s) for _,_,s in matrix()),45)


@unittest.skipUnless(os.getenv("RAID1_OPT_C"),"needs private receipts")
class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(os.environ["RAID1_OPT_C"])
        cls.report=reduce(cls.root)
        cls.raw=(cls.root/"orders/00-REF/console").read_text()
        cls.lines=[s.strip() for s in cls.raw.splitlines() if s.strip()]

    def test_replay(self):
        self.assertEqual(self.report["groups"]["orders"][0]["metrics"],perf(self.lines))
        self.assertEqual(len(self.report["pairs"]),24)

    def test_independent(self):
        other=runpy.run_path(str(HERE.parent/"orders.py"))
        independent=other["reduce"](other["collect"](self.root/"orders"))
        for a,b in zip(self.report["groups"]["orders"],independent["observed"],strict=True):
            for phase,metrics in a["metrics"].items():
                row=b["check" if phase=="free" else phase]
                self.assertEqual(metrics["ticks"],row["ticks"])
                self.assertAlmostEqual(metrics["cpu_ms_MiB"],row["ms_MiB"])
                self.assertAlmostEqual(metrics["logical_MiB_s"],row["rate_MiB_s"])

    def test_swapped(self):
        with self.assertRaises(ValueError):
            receipt(self.root/"orders/00-REF","perf","LDMIA",DEFAULT)

    def reject(self,prefix,pos,value):
        changed=self.lines.copy()
        idx=next(j for j,s in enumerate(changed) if s.startswith(prefix))
        fields=changed[idx].split()
        fields[pos]=str(value)
        changed[idx]=" ".join(fields)
        with self.assertRaises(ValueError):
            perf(changed)

    def test_sector(self):
        self.reject("B ",3,1)

    def test_undrained(self):
        self.reject("C ",9,1)

    def test_duration(self):
        self.reject("RESULT ",1,0)

    def test_missing_chunk(self):
        self.reject("READER ",1,0)

    def test_phase(self):
        self.reject("BEGIN ",1,"repair")

    def test_diag(self):
        raw=(self.root/"observation/00-DIAG/console").read_text().splitlines()
        i=raw.index("RC01-2-start")
        raw.insert(i+1,"AA==")
        with self.assertRaises(ValueError):
            observation(raw)

    def test_saturation(self):
        sim=json.loads((self.root/"sim.json").read_text())
        self.assertEqual((len(sim["rows"]),len(sim["envelope"])),(72,30))
        for cap in (16,32,None):
            for policy in ("native","carry"):
                ends=[r["end_us"] for r in sim["rows"]
                      if r["policy"]==policy and r["limit_MiB_s"]==cap and r["disk_MiB_s"]==28]
                self.assertEqual(len(ends),6)
                self.assertEqual(len(set(ends)),1)


if __name__=="__main__":
    unittest.main()
