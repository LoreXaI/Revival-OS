# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic controller checks only. No acquisition and no historical observations exported."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pairs
import reduce as r
import plan

BATCH = "closure-os-1"


def sample(plan_row, n):
    amount = [16,8,16,24,8,16][n-1]
    return dict(r.design(BATCH,n,plan_row), closure=dict(plan=plan_row), smb_bytes=amount*plan.MIB,
                nfs_bytes=400*plan.MIB, status="success", integrity=True, useful_ns=60*10**9,
                dashboard_p95_ns=10**8, dashboard_errors=0, smb_max_pause_ns=10**9,
                counter_busy_ns=59*10**9, idle_ns=10**9)


class TestClosure(unittest.TestCase):
    def setUp(self):
        self.rows = [sample(p,i) for i,p in enumerate(plan.plans()[BATCH],1)]

    def test_orders_and_strict_margin(self):
        info = pairs.report([self.rows])
        a,b = info["sessions"][0]["pairs"]
        self.assertEqual((a["order"],b["order"]), ("OS","SO"))
        self.assertEqual([x["above_margin"]["smb_bytes"] for x in (a,b)], [0,1])
        self.assertEqual([x["delta"]["smb_bytes"] for x in (a,b)], [8*plan.MIB,16*plan.MIB])
        self.rows[-1]["smb_bytes"] = 32*plan.MIB
        self.assertEqual(pairs.summarize(self.rows)["pairs"][1]["above_margin"]["smb_bytes"],0)

    def test_confirmation_separate(self):
        batch = "closure-cs-free-1"
        schedule = plan.plans()[batch]
        def make(name):
            return [sample(p,i) | r.design(name,i,p) for i,p in enumerate(schedule,1)]
        with patch.object(r,"plans",return_value={batch:schedule,pairs.CONFIRM:schedule}):
            primary = make(batch)
            confirmation = make(pairs.CONFIRM)
            confirmation[1]["smb_bytes"] = 100*plan.MIB
            expected = pairs.report([primary])
            with_extra = pairs.report([primary,confirmation])
            pooled = lambda d:[row for row in d["paired"] if row["session"]=="all"]
            self.assertEqual(pooled(expected),pooled(with_extra))
            self.assertEqual(pooled(pairs.report([confirmation])),[])
            self.assertEqual(with_extra["excluded_from_pooled"],[pairs.CONFIRM])

    def test_timeout_and_short_block(self):
        self.rows[1]["status"] = "timeout"
        self.rows[2]["status"] = "no_progress"
        self.rows[3]["status"] = "interrupted"
        out = pairs.report([self.rows[:4]])
        self.assertEqual(out["paired"], [])
        self.assertEqual(out["sessions"][0]["unstarted"],2)
        self.assertIsNone(out["sessions"][0]["drift"])
        self.assertEqual(out["sessions"][0]["attempts"]["timeout"],1)
        with self.assertRaises(ValueError):
            pairs.report([self.rows,self.rows])

    def test_missing_telemetry(self):
        with TemporaryDirectory() as tmp:
            case = Path(tmp)
            (case/"case.json").write_bytes(r.encode({}))
            (case/"phases.jsonl").write_bytes(r.encode(dict(smb=dict(status="protocol_timeout"))))
            row = r.partial(case,BATCH,1,plan.plans()[BATCH][0],6,["tcp-1.json"])
            self.assertEqual(row["smb_status"],"protocol_timeout")
            self.assertEqual(row["stop_reason"],"telemetry_missing")
            self.assertIsNone(row["integrity"])

    def test_mount_is_not_offered_traffic(self):
        with patch.object(r.x,"flows",return_value=[dict(protocol="smb"),dict(protocol="nfs")]):
            smb,nfs = r.sockets_for(None,{},dict(offer=None))
            self.assertNotIn("scope",smb)
            self.assertEqual(nfs["scope"],"no_offered_workload")

    def test_interrupted_export(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp)
            case = src/"case-01"
            case.mkdir()
            proof = {name:"a"*64 for name in ("closure.py","p0.py","plan.py","serve-perf",
                     "serve-perf-software","serve-perf-afalg","serve-copy-stream32")}
            proof.update({"serve-copy":r.COPY["launcher"], "tx-buffers.arm.so":r.COPY["tx"],
                          "p2.py":r.COPY["runner"]})
            (src/"close-provenance.json").write_bytes(r.encode(dict(sha256=proof, proofs=r.PROOFS,
                    production_reference="automatic at 8 MiB / stock")))
            (src/"run.json").write_bytes(r.encode(dict(plan=plan.plans()[BATCH])))
            (src/"cleanup.json").write_bytes(r.encode(dict(verified=True)))
            (case/"attempt.json").write_bytes(r.encode(dict(status="interrupted", exception="TimeoutError")))
            r.create(src/"out", BATCH, src)
            row, = r.load(src/"out")
            self.assertEqual(row["exception_class"], "TimeoutError")
            self.assertIsNone(row["smb_bytes"])
            data = src/"out/windows.jsonl"
            data.write_bytes(data.read_bytes().replace(b"TimeoutError", b"unclassified"))
            with self.assertRaises(ValueError):
                r.load(src/"out")


if __name__ == "__main__":
    unittest.main()
