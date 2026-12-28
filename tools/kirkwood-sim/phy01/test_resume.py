# SPDX-License-Identifier: GPL-3.0-or-later
"""Check published summaries without the operational adapters."""
from hashlib import sha256
import json
import unittest

from .reevaluate import ROOT
from .resume import HERE
from .transfer import read


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


class Functional(unittest.TestCase):
    def setUp(self):
        if not (ROOT/"custody.json").is_file():
            self.skipTest("separate documentation checkout")

    def test_owner(self):
        data = read(ROOT/"custody.json","abe9553abc5d9e8f14624c9f963329ed48441a1f3853710edd83966b8680e106")
        self.assertEqual(data["excluded_control"]["reason"],"NO_READER")
        runs = data["runs"].values()
        self.assertEqual({r["inputs_sha256"]["custody-v2.c"] for r in runs},
                         {pin(HERE/"custody/custody-v2.c")})
        cases = {c["case"]:c for r in runs for c in r["cases"]}
        self.assertEqual(len(cases),20)
        self.assertEqual(cases["replace"]["final"],"foreign_untouched")
        self.assertNotIn("cancel",cases["replace"]["hook_calls"])
        for name in ("postfail","late","fail"):
            self.assertEqual(cases[name]["final"],"unverified")
        for c in cases.values():
            times=c["from_armed_ms"]
            if "READY" in times:
                self.assertGreaterEqual(times["READY"]-times["ACK"],35000)
            self.assertLessEqual(c["hook_calls"].count("cancel"),1)
            if c["final"]=="cancelled_verified":
                self.assertEqual(c["hook_calls"][-3:],["cancel","post","post"])

    def test_anonymous(self):
        data=json.loads((ROOT/"reader.json").read_bytes())
        self.assertTrue(data["functional_only"])
        self.assertEqual(data["inputs"]["inputs"]["control"],pin(HERE/"reader/keeper.c"))
        self.assertEqual(data["inputs"]["inputs"]["source"],pin(HERE/"reader/reader96.c"))
        self.assertEqual(len(data["veto"]),6)
        for label,target in (("cold",0),("warm",32768)):
            attempts = data["series"][label]
            self.assertEqual("".join(r["arm"] for r in attempts),"NNNSSN")
            for r in attempts:
                self.assertEqual((r["pre_pages"], r["steps"]), (target,128))
        for a,b,c,d in data["space"].values():
            self.assertEqual((a,c),(b,d))


class Bench(unittest.TestCase):
    def test_control(self):
        from .native96 import MILESTONES, milestones
        times=[0,5,50,35051,78000,78001,80001,80002]
        rows=[f"{label} {ms}" for label,ms in zip(MILESTONES,times,strict=True)]
        rows[-1]+=" cancelled_verified"
        def encode(entries):
            return ("\n".join(entries)+"\n").encode()
        raw=encode(rows)
        pc=encode([f"{n+10} {r}" for n,r in enumerate(rows)])
        self.assertEqual(milestones(raw,pc)[0]["FINAL"],80002)
        with self.assertRaises(ValueError):
            milestones(raw,pc.replace(b"STOP",b"EXPIRED"))
        for old,new in ((b"35051",b"35049"),(b"cancelled_verified",b"unverified"),
                        (b"STOP",b"EXPIRED"),(b"80001",b"80000")):
            with self.assertRaises(ValueError):
                milestones(raw.replace(old,new),pc.replace(old,new))

    def test_priorities(self):
        from .native96 import snapshot
        data={"fields":dict(uptime_begin="1021.00 2",connections="0 0",sync_action="idle",
            power_0="spinning",power_1="spinning",publication="1010",attribute_0="720 25",
            attribute_1="720 23"), "rc":17, "query_sha256":"a"*64,
            "threads":[dict(tid=4242,start_ticks=5454,name="irq-cesa",nice=0,rt_priority=50,policy=1)]}
        row=snapshot(data)
        self.assertEqual(row["attribute_age_s"],[301,301])
        self.assertEqual(row["publication_age_s"],11)
        self.assertNotIn("4242",json.dumps(row))
        self.assertEqual(row["observed"][0]["rt_priority"],50)

    def test_register(self):
        from .register2 import register
        data=register()
        self.assertEqual(len(data["original_questions"]),60)
        self.assertEqual(len(data["extensions"]),6)
        self.assertEqual(len(set(x["id"] for x in data["extensions"])),6)
        self.assertTrue(all(x["outcome"] and x["record"] for x in data["extensions"]))

    def test_transport(self):
        from .native96 import sequence
        data=dict(query_sha256="b"*64,rc=255,fields={},threads=[],begin_ns=1,end_ns=8000000001)
        result=sequence([json.dumps(data).encode()])["edges"][0]
        self.assertTrue(result["no_frame"])
        self.assertNotIn("action",result)
        data["rc"]=0
        with self.assertRaises(ValueError):
            sequence([json.dumps(data).encode()])
        data.update(rc=255,transport_cause="no_route")
        self.assertEqual(sequence([json.dumps(data).encode()])["edges"][0]["transport_cause"],"no_route")

    def test_return_after_outage(self):
        from .native96 import sequence
        p=dict(query_sha256="b"*64,rc=0,threads=[],
               fields=dict(uptime_begin="130.4 4",sync_action="idle",connections="0 0",power_0="spinning",
                           power_1="spinning",boot="private",geometry="private",ge0="1 1000 full",ge1_carrier="0"))
        missing=dict(query_sha256="c"*64,rc=255,fields={},threads=[],begin_ns=10,end_ns=20)
        result=sequence(json.dumps(v).encode() for v in (p,missing,p))
        row=result["edges"][-1]
        self.assertTrue(row["same_boot_and_geometry_as_last_frame"])
        self.assertEqual(row["link"]["Mbps"],1000)
        self.assertNotIn("private",json.dumps(result))
        self.assertNotIn("since_previous_end_s",row)


class Withdrawal(unittest.TestCase):
    def test_native_receipts(self):
        from .native96 import native_receipts
        hooks = (b"start native_rc 0\nowned thermal 120 90 23 90 26\n"
                 b"cancel native-reply\npost idle\npost idle\n")
        data = {"hooks.log":hooks, "observation":b"", "intent":b"inodes\n",
                "cancel-attempt":b"once\n"}
        self.assertEqual(native_receipts(data)["idle_confirmations"],2)
        for key,bad in [("intent",b""),("observation",b"passed 0\n"),("cancel-attempt",b""),
                        ("hooks.log",hooks.replace(b"post idle\n",b"",1)),
                        ("hooks.log",hooks.replace(b"owned thermal",b"settling thermal"))]:
            with self.assertRaises(ValueError):
                native_receipts(dict(data,**{key:bad}))

    def test_isolated_archive(self):
        if not (ROOT/"solo.json").is_file():
            self.skipTest("separate documentation checkout")
        item=json.loads((ROOT/"solo.json").read_bytes())
        self.assertTrue(item["primary_metrics_complete"] and item["runner_eligible"])
        self.assertEqual(item["verified_files"],21)
        points=item["intervals"]
        self.assertEqual(len(points),8)
        self.assertEqual(sum(p["progress_KiB"] for p in points),item["solo"]["progress_KiB"])
        self.assertAlmostEqual(item["solo"]["mdstat_MiB_s"],1763520/1024/47.87)
        self.assertTrue(item["no_writes_within_windows"])
        self.assertFalse(item["no_member_writes_full_span"])
        end=item["between_samples"]["withdrawal"]
        self.assertEqual(end["array"]["write_sectors"],0)
        self.assertEqual([x["write_sectors"] for x in end["members"]],[4,4])
        self.assertEqual(json.loads((ROOT/"queues.json").read_bytes())["queue"],item["inventory"]["queue"])


class DurationBudget(unittest.TestCase):
    def test_isolated_clocks(self):
        from .mixed96 import project
        self.assertEqual(project(12_000_000_000,4_000_000_000),dict(zip("1235",[12,16,20,28])))
        with self.assertRaises(ValueError):
            project(2,3)
