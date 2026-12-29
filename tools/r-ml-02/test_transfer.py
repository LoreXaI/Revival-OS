import json
from pathlib import Path
import unittest
import evaluate as e
import bus,control,rank,timeline,latency

DIR=e.T.parents[1]/"wiki/docs/testing/evidence/r-ml-02/v1"
def data(file):
    return json.loads((DIR/(file+".json")).read_text())

class Transfer(unittest.TestCase):
    def test_choice(self):
        r=e.reduce(data("samples"))
        self.assertEqual(len(r),116)
        self.assertEqual(rank.evaluate(r),data("ranking"))
        self.assertFalse(any(x["eligible"] for x in rank.evaluate(r)))
        with self.assertRaises(ValueError): rank.evaluate(r[:-1])
    def test_balance(self):
        for marker,position in (("GATES",1),("C",3),("POINT",1),("LAT",1),("SPAN",1)):
            a=data("samples")
            next(row for row in a[0]["points"] if row[0]==marker)[position]="777"
            with self.assertRaises(ValueError): e.reduce(a)
    def test_trace(self):
        a=data("trace")
        next(x for x in a[0]["records"] if x[0]=="EVENTS")[1]="1"
        with self.assertRaises(ValueError): timeline.analyse(a)
    def test_replay(self):
        a=data("replay")
        a[0]["inputs"]["kit"]["note"]="0"
        with self.assertRaises(ValueError): control.audit(a)
    def test_bus(self):
        b=data("bus")
        self.assertEqual(bus.reduce(b["inputs"]),b["results"])
        self.assertAlmostEqual(bus.ceiling(128,20),103.099,places=2)
        b["inputs"]["LDMIA"]["parts"][0]["sectors"][0]+=1
        with self.assertRaises(ValueError): bus.reduce(b["inputs"])
    def test_selection_boundary(self):
        def row(label,rate,peak,exposure):
            return dict(tag="C4",panel="main",order="start",limit=16384,label=label,
                        job="long",**dict.fromkeys(e.METRICS,100))|dict(rate=rate,maximum=peak,
                                                                      overlap_rate=exposure)
        for rate,peak,exp,match,ok in [(103,110,97,True,True),(96,110,97,False,True),
                                       (100,110,96,False,True),(100,111,100,True,False)]:
            p,=e.pairs([row("A",100,100,100),row("B",rate,peak,exp)])
            self.assertEqual((p["matched"],p["service"]),(match,ok))
    def test_coverage(self):
        a=data("latency")["rows"]
        self.assertEqual(len(a),96)
        diag=[r["detail"] for r in a if r["panel"] in latency.WORK]
        self.assertEqual(len(diag),24)
        self.assertTrue(all(d["naps"]==0 and d["worker"]["done_covered"]>900 for d in diag))
        self.assertEqual(sum(r["detail"]["worst"]["driver"]>14000000 for r in a
                             if r["panel"]=="dispatch"),4)
    def test_identity(self):
        a=data("samples")
        a[0]["meta"]["kit"]["raid1.ko"]="0"
        with self.assertRaises(ValueError): e.reduce(a)

class Queues(unittest.TestCase):
    def test_alignment(self):
        import gzip,queues
        x=json.loads(gzip.decompress((DIR/"queue-samples.json.gz").read_bytes()))
        x[0]["host"]["reads"][0][1]+=256
        with self.assertRaisesRegex(ValueError,"host"): queues.report(x)
        x[0]["host"]["reads"][0][1]-=256
        next(r for r in x[0]["records"] if r[0]=="E" and r[2]=="97")[3]="0"
        with self.assertRaisesRegex(ValueError,"progress"): queues.report(x)

    def test_signature(self):
        boots=data("queues")
        self.assertEqual(len(boots),6)
        self.assertEqual(sum(b["boot"]["lsi_scripts_timer_start"] for b in boots[:4]),72)
        for b in boots[:4]:
            self.assertLess(b["idle_max_ns"],4000000)
            for x in b["phases"]:
                self.assertEqual(x["run_ms"],{"0":x["paired"]})
                self.assertEqual(x["refusals"],[0,0])
                self.assertEqual(x["stream"],{"flush":2})
                self.assertFalse(any(x["markers"][str(k)] for k in (87,88,91,92,93,94,100)))
                if b["name"].startswith("file"):
                    self.assertEqual(x["first_read_after_flush_marker"],x["worst"]["index"])
                else:
                    self.assertLess(x["worst"]["ns"],6000000)

    def test_ram(self):
        x=[r for r in data("ram")["pairs"] if r["pair"]=="D/B" and r["tag"]=="LDMIA"]
        self.assertEqual(len(x),2)
        self.assertTrue(all(r["matched"] and r["service"] and not r["cpu"] for r in x))
