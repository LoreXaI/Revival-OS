import json
from pathlib import Path
import unittest
from block_report import report
import pieces,aggregate,physical,distance

E=Path(__file__).resolve().parents[2]/"wiki/docs/testing/evidence/r-ml-01/v1"

def load(name):
    return json.loads((E/(name+".json")).read_text())

class Geometry(unittest.TestCase):
    def test_decouple(self):
        for i in range(4):
            for tail in range(1,129):
                s=["eq"]*4
                s[i]="ne"
                for repair in [True,False]:
                    out=pieces.evaluate(s,tail,repair)
                    self.assertEqual(sum(r[0] for r in out),tail if i==3 else 128)
                    self.assertEqual([j for j,t in enumerate(out) if t[1]],[i] if repair else [])
        self.assertEqual(json.loads(json.dumps(pieces.report())),load("pieces"))

    def test_disjoint_failures(self):
        out=pieces.evaluate(["xA","eq","eq","xB"],1,False)
        self.assertEqual(out,[(128,"A",False),(0,None,False),(0,None,False),(1,"B",False)])
        self.assertTrue(pieces.evaluate(["xx"],7,False)[0][2])
        for bad in (0,129):
            with self.assertRaises(ValueError):
                pieces.evaluate(["eq"],bad,False)

    def test_closure(self):
        groups=load("block_samples")
        rows=report(groups)
        self.assertEqual(rows,load("blocks"))
        self.assertEqual(len(rows),46)
        self.assertEqual(set(x["excess"] for x in rows),{0})
        group=groups[0]["points"]
        next(l for l in group if l[0]=="GATES")[1]="1"
        with self.assertRaises(ValueError):
            report(groups)

    def test_physical(self):
        data=load("physical")
        self.assertEqual(json.loads(json.dumps(physical.report(data["inputs"]))),data["derived"])

    def test_slots(self):
        rows=load("links")["rows"]
        edges=[e for r in rows for e in r["links"] if e["gap"]==4]
        self.assertTrue(edges)
        self.assertEqual({e["active_next"] for e in edges},{512})
        self.assertEqual(len([r for r in rows if r["mask"]==31]),6)
        with self.assertRaises(ValueError):
            aggregate.member([0]*17,1023,0)

    def test_pool(self):
        from pool_report import report as pooled
        inputs=load("pool_samples")
        output=pooled(inputs)
        self.assertEqual(len(output),24)
        self.assertEqual(output,load("pool"))
        self.assertEqual({x["hot_pages_MiB"] for x in output if x["pool"]==0},{1024})
        self.assertEqual({x["reuses"] for x in output if x["pool"]==2},{1023})
        next(x for x in inputs[0]["points"] if x[0]=="COUNTS")[1]="0,"*13+"1"
        with self.assertRaises(ValueError):
            pooled(inputs)



    def test_matched_matrix(self):
        from matched_report import report as compare
        inputs=load("matched_samples")
        output=compare(inputs)
        self.assertEqual(len(output["rows"]),104)
        self.assertEqual(output,load("matched"))
        self.assertTrue(all(x["forced"]>0 for x in output["rows"] if x["folio"]==2))
        light=[row for row in output["rows"] if row["suite"]=="light"]
        self.assertEqual(len(light),12)
        self.assertTrue(all(x["put_page_calls"] is None for x in light))
        for x in output["comparisons"]:
            self.assertEqual(x["within3"],abs(x["changes_pct"]["rate"])<=3)
        next(x for x in inputs[0]["points"] if x[0]=="PLAN")[1]="1"
        with self.assertRaises(ValueError):
            compare(inputs)

    def test_matched_probes(self):
        from matched_report import report as compare
        for boot,field in (("light-start",0),("alloc-return",19)):
            inputs=load("matched_samples")
            phases=next(b["points"] for b in inputs if b["name"]==boot)
            counts=next(x for x in phases if x[0]=="COUNTS")
            values=counts[1].split(",")
            values[field]="1024"
            counts[1]=",".join(values)
            with self.assertRaises(ValueError):
                compare(inputs)
