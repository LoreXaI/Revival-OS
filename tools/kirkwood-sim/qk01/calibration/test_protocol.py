"""Synthetic-only fixture and guards, incl. successful and unsuccessful one-shot reviews."""
import json
from pathlib import Path
import tempfile
import unittest

from . import VERSION, Registry, ref, canonical, decode
from .__main__ import transaction

D = dict(board="TS-419P+", **{k:ref(k) for k in ("firmware","drivers","kernel","configuration","hardware")})
CELL = dict(id="x", subsystem="H0", workload="raid1-check", metric="completion-p95",
            boundary="member", clock="nas-monotonic", unit="ns")
BASE = dict(domain=D, version="base", parent=None, model_sha256=ref("model"),
            coefficients={"seek_ns":250000}, trained_on=[], step=None)
NEXT = dict(BASE,version="proposal",parent=ref(BASE),trained_on=["dev"],
            coefficients={"seek_ns":225000},step=500)


def event(op, data):
    return dict(schema=VERSION, source_kind="synthetic", op=op, data=data)


def plan(name, split, **kw):
    d = dict(id=name,domain=D,parent_session="session-"+name,split=split,
             fit_allowed=split=="development",cases=[CELL],plan_sha256=ref("plan-"+name))
    return event("register",dict(d,**kw))


def obs(name, actual=100):
    return dict(batch=name,domain=D,manifest=ref("archive-"+name),plan_sha256=ref("plan-"+name),
                measurements={"x":actual},missing={"x":"timeout"} if actual is None else {})


def cast(name, proposed=102):
    pred = dict(simple=115,current=110,proposed=proposed,perturbed={"seek_ns":104} if name=="dev" else {})
    return event("forecast",dict(batch=name,profile=ref(NEXT),domain=D,predictions={"x":pred},
                                 plan_sha256=ref("plan-"+name),baseline_sha256=ref("mean")))


def example():
    return [event("profile",BASE),plan("dev","development"),event("observe",obs("dev")),
            event("profile",NEXT),cast("dev"),plan("past","history"),event("observe",obs("past")),
            cast("past"),plan("val1","validation"),cast("val1"),event("observe",obs("val1")),
            plan("val2","validation"),cast("val2"),event("observe",obs("val2")),
            plan("blind","reserve"),cast("blind"),event("freeze",dict(profile=ref(NEXT),reserve="blind"))]


def run(events):
    book = Registry("synthetic")
    for e in events:
        book.apply(e)
    return book


def assess(n=100):
    return dict(profile=ref(NEXT),external=obs("blind",n),review_sha256=ref("external-audit"))


UNDO = event("restore",dict(profile=ref(BASE),reason="example"))


class Protocol(unittest.TestCase):
    def test_sensitivity(self):
        book = run(example())
        score, = book.score("dev",ref(NEXT))
        self.assertEqual(score["candidates"],[dict(coefficient="seek_ns", reduction_in_abs_error=6,n=1)])
        self.assertEqual(score["proposed"]["mae"],2)
        self.assertEqual(score["current"]["sum_signed"],10)

    def test_partitions(self):
        for bad in [plan("alias","reserve",parent_session="session-dev"),
                    plan("alias","validation",plan_sha256=ref("plan-dev")),
                    plan("alias","validation",fit_allowed=True),event("observe",obs("dev")),
                    dict(plan("id","history"),source_kind="physical"),
                    event("profile",dict(NEXT,trained_on=["val1"])),
                    event("profile",dict(NEXT,step=0)),
                    event("profile",dict(NEXT,domain=dict(D,board="TS-419")))]:
            with self.subTest(op=bad["op"]), self.assertRaises((ValueError,KeyError)):
                run(example()[:3]+[bad])

    def test_regression_and_scope(self):
        for ix, bad in [(7,cast("past",111)),(9,cast("val1",110)),(10,event("observe",obs("val1",None))),
                        (12,cast("val2",115)),(13,event("observe",dict(obs("val2"),domain=dict(D,kernel=ref(42))))),
                        (11,plan("val2","validation",parent_session="session-val1")),
                        (11,plan("val2","validation",cases=[dict(CELL,unit="us")])),
                        (15,event("observe",obs("blind")))]:
            seq = example()
            seq[ix] = bad
            with self.subTest(index=ix), self.assertRaises((ValueError,KeyError)):
                run(seq)
        seq = example()
        seq[9],seq[10] = seq[10],seq[9]
        with self.assertRaises(ValueError):
            run(seq)

    def test_custody_and_reversal(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"ledger"
            request = Path(temp)/"input"
            def invoke(cmd, payload):
                request.write_bytes(canonical(payload))
                return transaction(path,"synthetic",cmd,request)
            invoke("append",example())
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                invoke("append",event("receipt",{}))
            self.assertEqual(path.read_bytes(),before)
            result = invoke("review",assess())
            self.assertEqual(result["reports"][0]["active"],ref(NEXT))
            self.assertNotIn(ref("sensitive"),path.read_text())
            self.assertEqual(decode(path.read_bytes())["events"][-1]["op"],"receipt")
            self.assertNotIn("measurements",decode(path.read_bytes())["events"][-1]["data"])
            with self.assertRaises(ValueError):
                invoke("review",assess())
            invoke("append",UNDO)
            status = transaction(path,"synthetic","status")
            self.assertEqual(status["active"][ref(D)],ref(BASE))
            path.write_bytes(path.read_bytes().replace(b"example",b"altered"))
            with self.assertRaises(ValueError):
                transaction(path,"synthetic","status")

    def test_rejection_consumes(self):
        for actual in [110,None]:
            book = run(example())
            r = book.adjudicate(ref(NEXT),obs("blind",actual),ref("review"))
            self.assertFalse(r["pass"])
            book._accept(r)
            self.assertEqual(book.active[ref(D)],ref(BASE))
            with self.assertRaises(ValueError):
                book.adjudicate(ref(NEXT),obs("blind"),ref("review"))


if __name__ == "__main__":
    print(json.dumps({"append":example(),"review":assess(),"restore":UNDO},indent=2))
