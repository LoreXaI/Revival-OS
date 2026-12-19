import csv
import io
from pathlib import Path
import subprocess
import sys
import unittest

from core.lab import Machine
from profiles.workloads import STAGES, arrivals, HORIZON, shifted

ROOT = Path(__file__).resolve().parents[1]
PHASE3 = ROOT.parents[1] / "docs/evidence/v1.91-rc1/sata-mv/sim"


class Integrated(unittest.TestCase):
    def test_import_and_races(self):
        for name in ("irq.py", "edma.py"):
            ref = (PHASE3 / name).read_bytes().replace(b"from irq import", b"from devices.irq import")
            self.assertEqual((ROOT/"devices"/name).read_bytes(), ref)
        code = """
import sys, runpy
from devices import irq, edma
sys.modules.update(irq=irq, edma=edma)
sys.path.insert(0,sys.argv[1])
runpy.run_module("sensitivity", run_name="__main__")
"""
        data = subprocess.check_output([sys.executable, "-B", "-c", code, str(PHASE3)], cwd=ROOT)
        self.assertEqual(data, (PHASE3/"sensitivity.tsv").read_bytes())
        rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
        self.assertEqual(len(rows), 960)
        self.assertEqual(sum(r["verdict"]=="pending" for r in rows), 32)

    def test_zero_cost(self):
        for (stage, _), n in zip(STAGES, (3, 2, 1)):
            for mode in ("eth", "disk", "both"):
                events = [(0,"rx",40), (250000,"tx",63)] if mode != "disk" else []
                if mode != "eth":
                    events += [(250000,"sata",0), (250000,"sata",1)]
                m = Machine(stage, profile="zero").run(events, 500000)
                self.assertEqual(m.status, "success")
                self.assertEqual(m.clock.totals["idle"], 500000)
                self.assertEqual(m.stats["polls"], n if mode != "disk" else 0)
                self.assertEqual(m.stats["sata_done"], 2 if mode != "eth" else 0)
                self.assertTrue(m.sata.quiet())

    def test_both_visible(self):
        for first in (True, False):
            m = Machine("c2", trace=True, cpu_first=first).run(
                [(0,"sata",0), (1000,"tx",32), (3000,"app",128)], 100000)
            self.assertEqual([j[0] for j in m.clock.jobs],
                             ["orion","mac.irq","sata.irq","poll","block.end","producer"])
            self.assertEqual(m.clock.blocked, 6340)
            self.assertEqual(m.stats["irq_entries"], 1)
            self.assertEqual(m.status, "success")

    def test_offset(self):
        for offset, finish in ((0,40991), (2000,40991), (60000,34751)):
            m = Machine("c2", trace=True).run(shifted(offset), 100000)
            self.assertEqual(m.delays["app"], [finish-3000])
            self.assertEqual(m.clock.blocked, 7540)
            self.assertEqual(any(e["reason"] == "preempt" for e in m.clock.trace), offset == 2000)
            self.assertEqual(m.status, "success")

    def test_limit(self):
        m = Machine("r4").run([(0,"sata",0)]*32, 1000000)
        self.assertEqual((m.status,m.stats["drops"],m.stats["sata_done"]), ("error",1,31))
        for kind,n in (("rx",128),("tx",512)):
            m = Machine("r4").run([(0,kind,10**9)], 1000000)
            self.assertEqual(m.stats["drops"], 10**9-n)
        with self.assertRaises(ValueError):
            Machine("c2").run([(0,"sata",2)], 10000)

    def test_censor(self):
        for kind,t,status in (("rx",250000,"timeout"),("tx",4900,"timeout"),
                              ("ext",1000,"timeout"),("ext",10000,"no_progress")):
            m = Machine("c2").run([(0,kind,1)],t)
            self.assertEqual(m.status, status)
        for fault in ("fail_at","map_error_at"):
            m = Machine("r4")
            m.first_fault = {fault:1}
            m.run([(0,"rx",1)],101000000)
            self.assertEqual(m.stats["refill_success"], 1)
            self.assertEqual(m.stats["refill_attempts"], 2)
            self.assertGreater(m.decisions[-1]["time_ns"],100000000)
            self.assertEqual(m.status,"error" if fault=="map_error_at" else "success")

    def test_sensitivity(self):
        def rank(network, profile):
            ms = [Machine(s,profile=profile).run(arrivals(network,"light",17), HORIZON)
                  for s,_ in STAGES]
            self.assertTrue(all(m.status == "success" for m in ms))
            return [m.mac.stage for m in sorted(ms,key=lambda m: -m.clock.totals["idle"])]
        self.assertEqual(rank("edge","mid")[0],"c2")
        self.assertEqual(rank("edge","high"),["c1","r4","c2"])
        self.assertEqual(rank("spaced","high")[0],"c2")
