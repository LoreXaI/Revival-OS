import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from oracle import evaluate,read


class Oracle(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        for i,split in enumerate(("train","validation")):
            runs={}
            for arm,cost in (("r4",10 if i else 150),("c1",100),("c2",100)):
                runs[arm]=dict(cpu_ns=cost,demand={"rx":1},completed={"rx":1},unmet={"rx":0},
                               reasons=["late_rx"] if i and arm=="r4" else [],status="success",
                               drops=0,map_errors=0,holes=0)
            row=dict(source_kind="simulated",cfg=dict(split=split,family=split,seeds=[i]),
                     prefix_hash=split+"-old",trace_hash=split+"-new",runs=runs)
            (self.path/(split+".jsonl")).write_text(json.dumps(row))

    def test_invalid_faster_arm_and_no_test_data(self):
        self.assertEqual(evaluate(self.path)["decision"],"NO_GO")
        with self.assertRaisesRegex(ValueError,"sealed"):
            read(self.path,"test")

    def test_demand(self):
        p=self.path/"validation.jsonl"
        row=json.loads(p.read_bytes())
        row["runs"]["r4"]["demand"]["rx"]=0
        p.write_text(json.dumps(row))
        with self.assertRaisesRegex(ValueError,"unequal"):
            evaluate(self.path)

    def test_repeated_family(self):
        p=self.path/"validation.jsonl"
        row=json.loads(p.read_bytes())
        row["cfg"]["family"]="train"
        p.write_text(json.dumps(row))
        with self.assertRaisesRegex(ValueError,"leakage"):
            evaluate(self.path)
