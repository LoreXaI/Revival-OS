# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
import hashlib
from itertools import product
import json
from pathlib import Path
import unittest

from eth06.observer.protocol import ordinary
from eth06 import observer_sensitivity as sensitivity
from eth06.observer import check05, compare, forecast, guest_check, sweep

DATA=sweep.ROOT/"eth06/observer-v1"


class Observers(unittest.TestCase):
    def observation(self, name):
        return json.loads((DATA.parent/"observer-v2"/(name+".json")).read_bytes())

    def test_ordinary_standby(self):
        spans=ordinary.report(self.observation("ordinary"))
        self.assertEqual(spans,self.observation("ordinary-spans"))
        core=spans["ord-1"]["quiet"]
        self.assertEqual((core["busy_ticks"],sum(core["system_ticks"]),core["task_creations"]),
                         (125,800,222))

    def test_invalid_standby(self):
        base=self.observation("ordinary")
        for key,value in (("capture_sha256",""),("timing_eligible",True),("paired",True),
                          ("physical",False),("fit_allowed",True),("tick_ns",1)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                ordinary.report({**base,key:value})
        for edit in ("order","overlap","child","counter","cadence"):
            data=deepcopy(base)
            points=data["cases"]["ord-1"]
            if edit=="order":
                points.reverse()
            elif edit=="overlap":
                points[1]["send"]=points[0]["reply"]-1
            elif edit=="child":
                points[-1]["shell"][2]+=1
            elif edit=="counter":
                points[-1]["tasks"]=0
            else:
                for key in ("lo","hi"):
                    points[-1][key]+=10**9
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                ordinary.report(data)

    def test_offline_observer_scope(self):
        proof=self.observation("qualification")
        self.assertFalse(proof["device_executed"] or proof["monitor_qualified"])
        for name in ("channels","common"):
            self.assertEqual(self.observation(name),json.loads(
                (Path(__file__).parent/"eth06/observer/protocol"/(name+".json")).read_bytes()))
        pairs=self.observation("common")
        self.assertEqual(len(pairs),28)
        self.assertTrue(all(v["shell"]==v["c"] and v["same_frame"] for v in pairs.values()))
        for arch in ("host","arm"):
            result=self.observation(arch+"-dual")
            self.assertFalse(result["physical"] or result["fit_allowed"])
            self.assertEqual(result["executable_sha256"],proof["build_twice_sha256"][arch+"-fixture"])
            self.assertEqual(result["outcomes"]["none"],"both-post")

    def test_radius(self):
        self.assertEqual(sensitivity.tie_fraction(2,3),.2)
        self.assertEqual(sensitivity.tie_fraction(0,0),0)
        with self.assertRaises(ValueError):
            sensitivity.tie_fraction(-1,0)

    def test_no_rescue(self):
        review=sensitivity.report()
        self.assertEqual(json.loads((DATA/"sensitivity.json").read_bytes()),review)
        old=review["mem03_samba"]
        self.assertFalse(old["all_busy_pairs_within_cap"])
        self.assertEqual(old["contrasts"][4]["min_abs_differential_to_cap_ns"],883000000)

    def test_freeze(self):
        raw=(DATA/"prediction.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),check05.FORECAST)
        prediction=json.loads(raw)
        self.assertFalse(prediction["deployment_allowed"])
        self.assertEqual(prediction["grid_count"],7776)
        self.assertEqual(prediction["anchors"],sweep.inputs())
        self.assertEqual(prediction["grid_sha256"],forecast.PIN)
        self.assertEqual(list(json.loads((DATA/"sweep-plan.json").read_bytes())["axes"].keys()),
                         sorted(sweep.DESIGN))
        with self.assertRaises(ValueError):
            check05.report(b"",raw+b" ")
        with self.assertRaises(ValueError):
            forecast.report(b"bad")

    def test_phase_and_conservation(self):
        base=sweep.inputs()
        for arm,batch,parts in product(sweep.ARMS,(1,2),(1,8)):
            y=sweep.trial(base,4,1,100,100,0,batch,parts,arm)
            self.assertLess(y["gap45_ns"],y["elapsed_ns"])
            self.assertLessEqual(y["busy_ns"],y["elapsed_ns"])
            self.assertEqual(y["busy_ns"],y["worker_ns"]+y["guard_ns"]+612500000)
        # With no supervision cost, nominal phase must have no effect.
        self.assertEqual(sweep.trial(base,4,1,0,100,0,1,1,"shell"),
                         sweep.trial(base,4,15,0,100,0,1,8,"local"))

    def test_history(self):
        score=json.loads((DATA/"check05.json").read_bytes())
        self.assertEqual(score["pair"],check05.pair05())
        self.assertEqual(score["forecast_sha256"],check05.FORECAST)
        self.assertEqual(score["shell_dashboard_active"]["4"]["matches"]["joint"],0)
        pair=check05.pair05()
        self.assertEqual(check05.evaluate([pair],pair)["matches"]["joint"],1)

    def test_guest(self):
        self.assertEqual(guest_check.report(DATA),json.loads((DATA/"guest-check.json").read_bytes()))
        for bad in (False,True):
            guest=json.loads((DATA/"guest-06.json").read_bytes())
            if bad:
                guest["cases"][0]["samples"]=[]
            else:
                guest["cases"][0]["encrypted_interim_B"][0]=[120]
            with self.assertRaises(ValueError):
                guest_check.summary(guest,True,8388608)

    def test_matched_schedule(self):
        records=[]
        for i,(p,order) in enumerate(compare.schedule()):
            for arm in order:
                records.append(dict(arm=arm,phase=p,elapsed_ns=100+(2*i-7 if arm=="shell" else 0),
                                    gap45_ns=10,busy_ns=80,worker_ns=30,
                                    integrity=True,covered=True,same_profile=True,clock_verified=True))
        score=compare.compare(records)
        self.assertFalse(score["promotion"])
        local=score["observers"]["local"]
        self.assertAlmostEqual(local["speed_paired_pct"],0)
        self.assertLess(local["mad_elapsed_delta_ns"],0)
        with self.assertRaises(ValueError):
            compare.compare(records[1:])
        records[2]["covered"]=False
        with self.assertRaises(ValueError):
            compare.compare(records)

    def test_synthetic_master(self):
        rows=json.loads((DATA/"health-check.json").read_bytes())["results"]
        for k,r in rows.items():
            for control in ("cat","read"):
                self.assertEqual(r[control+"_explicit"]["accepted"],k=="good")
                self.assertEqual(r[control]["accepted"],k in ("good","first_fd","second_fd","exe"))
        counts=json.loads((DATA/"health-forks.json").read_bytes())
        for n,r in counts["fd_visited_per_master"].items():
            self.assertEqual(r["cat1"],54+4*int(n))
            self.assertEqual(r["read2"],2*(r["cat1"]-11))
        for name,value in counts["scripts"].items():
            path=Path(__file__).parent/"eth06/observer/oracle"/name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),value)

    def test_explicit_fields(self):
        cases=json.loads((DATA/"fragment-check.json").read_bytes())["accepted"]
        self.assertEqual(len(cases),28)
        for label,accept in cases.items():
            self.assertEqual(accept,[label in ("valid","valid_irq")]*3)
        self.assertEqual(guest_check.report(DATA,legacy=False),
                         json.loads((DATA/"guest-explicit.json").read_bytes()))
