# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic QK-01 lifetimes, including ambiguous attribution and trace end."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

from integrated_lifetimes import audit, extract_case, report, NS, HEALTH, EVENTS, PROTECTION


def example():
    return dict(bounds=[10*NS,310*NS], trace_end=310*NS+1, tail=25*NS, pins=["1"*64,"2"*64],
        tasks=[
            dict(pid=4,source="health",start=1*NS,enqueue=6*NS,
                 locks=[[2*NS,3*NS,0],[4*NS,5*NS,0]],end=[8*NS,0],
                 trace=[["thermal","begin"],["thermal","admitted"],["thermal","submit",5]]),
            dict(pid=7,source="events",start=19*NS,enqueue=24*NS,
                 locks=[[20*NS,21*NS,0],[22*NS,23*NS,0]],end=[26*NS,0],trace=[]),
            dict(pid=10,source="events",start=49*NS,enqueue=None,
                 locks=[[50*NS,51*NS,0],[52*NS,53*NS,75<<8]],end=[54*NS,75<<8],trace=[]),
            dict(pid=13,source="health",start=55*NS,enqueue=None,
                 locks=[[56*NS,57*NS,75<<8]],end=[58*NS,75<<8],
                 trace=[["sample","begin"],["sample","lock8",75]]),
            dict(pid=15,source="health",start=310*NS,enqueue=None,locks=[],end=None,
                 trace=[["thermal","begin"]])],
        receipts=[dict(id=t*NS,input_uptime=5,evaluated=t,mode="normal",current=True,
                       expired=False,policy_match=True,capacity_rc=0) for t in (7,25)])


class Tests(unittest.TestCase):
    def setUp(self):
        self.case=example()

    def test_reuse_contention_and_cut(self):
        out=audit(self.case)
        self.assertEqual(out["receipts"],2)
        self.assertEqual(out["events_reusing_health_stamp"],1)
        self.assertEqual(out["exec_starts"],dict(pre=1, window=4))
        self.assertEqual(out["counts"],{"thermal.receipt.rc0":1,"events.receipt.rc0":1,
            "events.lock9.rc75":1,"sample.lock8.rc75":1,"thermal.censored":1})

    def test_binary(self):
        events=[]
        def record(at, value, pid, tag, image=b""):
            events.append(struct.pack("<QQII24s",at,value,pid,ord(tag),image))
        console=["MARK open 10000000000 0","MARK close 310000000000 1"]
        for task in self.case["tasks"]:
            pid=task["pid"]
            record(task["start"]-1,1,pid,"F")
            record(task["start"],pid,pid,"E",(HEALTH if task["source"]=="health" else EVENTS).encode())
            for i,(start,stop,status) in enumerate(task["locks"],1):
                record(start-1,pid,pid+i,"F")
                record(start,pid+i,pid+i,"E",PROTECTION.encode())
                record(stop,status,pid+i,"X")
            if task["enqueue"]:
                record(task["enqueue"],pid,pid,"E",PROTECTION.encode())
            if task["end"]:
                record(task["end"][0],task["end"][1],pid,"X")
            for line in task["trace"]:
                console.append("QKS 1.00 "+str(pid)+" "+" ".join(map(str,line)))
        record(self.case["trace_end"],0,1,"S")
        console.extend(["QKH "+json.dumps(dict(receipts=self.case["receipts"],
                                               evaluated_id=self.case["tail"])),"QK_IDLE_DONE"])
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"console").write_text("\r\n".join(console))
            (d/"events").write_bytes(b"".join(events))
            self.assertEqual(audit(extract_case(d)),audit(self.case))
            (d/"events").write_bytes(b"".join(events+[events[0]]))
            self.assertRaises(ValueError,extract_case,d)

    def test_foreign_stamp(self):
        self.case["receipts"][0]["input_uptime"]=4
        self.assertRaises(ValueError,audit,self.case)

    def test_bad_child_status(self):
        self.case["tasks"][2]["locks"][1][2]=1<<8
        self.assertRaises(ValueError,audit,self.case)

    def test_wrong_lock(self):
        self.case["tasks"][3]["trace"][-1][1]="lock9"
        self.assertRaises(ValueError,audit,self.case)

    def test_after_exec_not_a_skip(self):
        self.case["tasks"][1]["end"][1]=75<<8
        self.assertEqual(audit(self.case)["counts"]["events.receipt.rc75"],1)

    def test_pid_reuse(self):
        self.case["tasks"][-1]["pid"]=4
        self.assertRaises(ValueError,audit,self.case)

    def test_censored_enqueue(self):
        self.case["tasks"][1]["end"]=None
        self.assertRaises(ValueError,audit,self.case)

    def test_multiple_candidates(self):
        self.case["tasks"][0]["end"][0]=30*NS
        self.assertRaises(ValueError,audit,self.case)

    def test_unmatched_generation(self):
        self.case["tasks"].pop(1)
        self.assertRaises(ValueError,audit,self.case)

    def test_tail(self):
        self.case["tail"]+=1
        self.assertRaises(ValueError,audit,self.case)

    def test_incomplete_block(self):
        self.assertRaises(ValueError,report,{"near-ref":self.case})
