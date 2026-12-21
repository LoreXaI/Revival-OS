# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic contracts. Run python3 -B -m unittest eth06.observer.test_validation."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest

from . import validation as v


def encode(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False).encode()


def pin(text):
    return sha256(text.encode()).hexdigest()


def example(dashboard=False):
    plan = dict(schema=v.SCHEMA,origin="synthetic",mode="get-off",
                grid_sha256=v.GRID,forecast_plan_sha256=v.PLAN_PIN,fit_allowed=False,
                context=dict(nfs="solo",dashboard=dashboard,disk="spinning",pressure=False),
                qualification_sha256=pin("qualification"),aa_sha256=pin("AA"),
                profile="H3-S1-RAM-49-MiB-4s-1s",sequence=[],pairs=[["a","b"],["d","c"]])
    data = dict(schema=v.SCHEMA,origin="synthetic",mode="get-off",rows=[],
                checks=dict.fromkeys(v.CHECKS,True),manifest_sha256=pin("manifest"))
    for tag,arm in zip("abcd",["0011","1011","1011","0011"]):
        spec = dict(id=tag,arm=arm,pins={k:pin(k+arm[:2] if k=="smb" else k) for k in v.HASHES})
        plan["sequence"].append(spec)
        phase = None if tag in "ab" else 3
        data["rows"].append(dict(**deepcopy(spec),source_sha256=pin(tag),verified=True,
                                 sizes_B=v.SIZES.copy(),phase=phase,probe="off",retransmissions=0,
                                 phase_sha256=None if phase is None else pin("phase-"+tag),
                                 sink_ns=[i*800_000_000 for i in range(1,7)]+[5_400_000_000],
                                 dashboard_trace=dict(period_ns=1_000_000_000,first_target_ns=150_000_000,
                                     requested_minus_begin_ns=None,due_ns=None,
                                     starts_ns=[151_000_000+i*10**9 for i in range(6)],
                                     cadence_verified=True,sha256=pin("cadence-"+tag)) if dashboard else None,
                                 cpu=dict(busy_ns=3_500_000_000,worker_ns=1_800_000_000,
                                          uncertainty_ns=20_000_000,same_interval=True)))
    data["plan_sha256"] = sha256(encode(plan)).hexdigest()
    return plan,data


def synthetic_grid():
    # Deliberately unattributed stand-ins, never accepted by the file loader.
    grid = {}
    for p in v.PROFILES:
        for i in v.PHASES:
            for arm in ("0011","1011"):
                end = 5_000_000_000+i*10_000_000-(100_000_000 if arm=="1011" else 0)
                sink = [i*700_000_000 for i in range(1,7)]+[end]
                grid[("solo",True,"spinning",False,p),arm,i] = grid[v.PRIMARY[:4]+(p,),arm,i] = v.metrics(dict(sink_ns=sink,
                    cpu=dict(same_interval=True,uncertainty_ns=0,
                             busy_ns=3_000_000_000,worker_ns=1_700_000_000)))
    for row in grid.values():
        row.update(cpu_ns={"worker":1},late_services=[],completions_ns=[1,2])
    return grid


class Validation(unittest.TestCase):
    def score(self,plan,data):
        ctx = v.config(plan)
        rows = v.check_rows(plan,data)
        return v.get_scores(synthetic_grid(),ctx,rows,plan["pairs"])

    def test_orders_and_phase(self):
        r = self.score(*example())
        first,second = r["contrasts"]
        self.assertEqual((first["order"],second["order"]),("AB","BA"))
        self.assertEqual(first["profiles"]["central"]["possible_phase_count"],64)
        self.assertEqual(second["profiles"]["central"]["possible_phase_count"],1)
        self.assertEqual(first["profiles"]["central"]["compatible"]["elapsed_ns"]["forecast"],
                         [-180_000_000,-100_000_000,-20_000_000])
        self.assertEqual(first["profiles"]["central"]["same_phase_reference"]["elapsed_ns"]["forecast"],
                         [-100_000_000]*3)
        self.assertIn("fixed_tx_wall",first["sensitivity_only"])
        self.assertEqual(second["profiles"]["central"]["compatible"]["elapsed_ns"]["error"],100_000_000)

    def test_on_separate(self):
        plan,data = example(True)
        trace = data["rows"][0]["dashboard_trace"]
        trace["first_target_ns"] = 147_000_000
        r = self.score(plan,data)
        self.assertNotIn("sensitivity_only",r["contrasts"][0])
        offset = r["levels"][0]["dashboard"]
        self.assertEqual(offset["first_actual_minus_model_ns"],1_000_000)
        self.assertEqual(offset["nominal_minus_model_ns"],-3_000_000)
        self.assertIsNone(offset["actual_minus_target_ns"])
        self.assertIsNone(offset["first_target_minus_model_ns"])
        self.assertEqual(offset["actual_minus_ideal_train_ns"],[1_000_000]*6)
        for k,bad in (("period_ns",2*10**9),("starts_ns",[1,2]),("starts_ns",[1,2,2]),
                      ("cadence_verified",False),("starts_ns",[1,2,6_000_000_000])):
            with self.subTest(field=k),self.assertRaises(ValueError):
                plan,data = example(True)
                data["rows"][0]["dashboard_trace"][k] = bad
                self.score(plan,data)

    def test_dashboard_skips_and_clock_origin(self):
        plan,data = example(True)
        row = data["rows"][0]
        trace = row["dashboard_trace"]
        trace.update(requested_minus_begin_ns=-3_000_000,
                     starts_ns=[151_000_000,2_151_000_000,3_151_000_000],
                     due_ns=[147_000_000,2_147_000_000,3_147_000_000])
        offset = self.score(plan,data)["levels"][0]["dashboard"]
        self.assertEqual(offset["skipped_between"],[1,0])
        self.assertEqual(offset["actual_minus_target_ns"],[4_000_000]*3)
        self.assertEqual(offset["first_target_minus_model_ns"],-3_000_000)
        for k,bad in (("requested_minus_begin_ns",None),("requested_minus_begin_ns",1),
                      ("due_ns",trace["due_ns"][:2]),("due_ns",[1,2,3]),
                      ("starts_ns",trace["starts_ns"][:2]+[row["sink_ns"][-1]])):
            with self.subTest(field=k),self.assertRaises(ValueError):
                v.dashboard_offset(dict(row,dashboard_trace={**trace,k:bad}),True)

    def test_no_invented_metrics(self):
        plan,data = example()
        data["rows"][0]["cpu"] = None
        data["rows"][0]["sink_ns"] = [i*500_000_000 for i in range(1,8)]
        r = self.score(plan,data)
        x = r["levels"][0]["profiles"]["central"]
        self.assertNotIn("busy_ns",x)
        self.assertNotIn("smb_4s_MiB",x)
        self.assertNotIn("worker_ns",r["contrasts"][0]["profiles"]["central"]["compatible"])
        self.assertEqual(x["elapsed_ns"]["error"],-1_570_000_000)

    def test_reject_batch(self):
        for edit in ("repeated","truncated","reordered","mode","shape","failed","phase",
                     "coverage","clock","guard","identity","contamination","coincident",
                     "fractional","pinned","overflow","zero","scope","reserved","aa","format"):
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                plan,data = example()
                x,y = data["rows"][:2]
                if edit=="repeated": x["source_sha256"]=y["source_sha256"]
                if edit=="truncated": data["rows"].pop()
                if edit=="reordered": data["rows"].reverse()
                if edit=="mode": x["probe"]="timed"
                if edit=="shape": x["sizes_B"][1]-=1
                if edit=="failed": x["verified"]=1
                if edit=="phase": x["phase"]=True
                if edit=="coverage": data["checks"]["coverage"]=False
                if edit=="clock": x["cpu"]["same_interval"]=False
                if edit=="guard": x["pins"]["guard"]=pin("other")
                if edit=="identity": x["id"]="c"
                if edit=="contamination": x["retransmissions"]=1
                if edit=="coincident": x["sink_ns"][1]=x["sink_ns"][0]
                if edit=="fractional": x["sink_ns"][1]=1.5e9
                if edit=="pinned": plan["grid_sha256"]=pin("different")
                if edit=="overflow": x["cpu"]["busy_ns"]=6_000_000_000
                if edit=="zero": x["source_sha256"]="0"*64
                if edit=="scope": plan["context"]["disk"]="standby"
                if edit=="reserved": plan["origin"]=data["origin"]="reserve"
                if edit=="aa": plan["aa_sha256"]=None
                if edit=="format": x["compared_to"]=0
                self.score(plan,data)

    def test_no_repairing(self):
        for pairs in [[["a","a"]],[["a","d"],["d","c"]],[["a","b"]]]:
            plan,data = example()
            plan["pairs"] = pairs
            with self.assertRaises(ValueError):
                self.score(plan,data)

    def test_pins(self):
        with self.assertRaises(ValueError):
            v.decode(b'{"phase":1,"phase":3}')
        with self.assertRaisesRegex(ValueError,"test_validation"):
            v.load_grid(Path(__file__))

    def test_repeatability_not_arm_selection(self):
        plan,data = example()
        plan["aa_sha256"] = None
        for seq in (plan["sequence"], data["rows"]):
            for r in seq:
                r["arm"] = "0011"
                r["pins"] = deepcopy(seq[0]["pins"])
        r = self.score(plan,data)
        self.assertEqual(len(r["contrasts"]),2)
        self.assertNotIn("sensitivity_only",r["contrasts"][0])
        self.assertEqual(r["contrasts"][0]["cpu_delta_uncertainty_ns"],40_000_000)


def trace(tag="a",variant="stock",probe=None):
    records=[]
    for i,size in enumerate(v.SIZES):
        start=i*1000
        count=69 if i<6 else 9
        records.append(dict(seq=i+1,offset_B=i*v.SIZES[0],file_B=size,message_B=size+80,
                            src_mod64=40,dst_mod64=24,provider="marvell",fallback_ops=0,
                            cbc=count,ecb=count,thread_id="T1",tx_start_ns=start,tx_end_ns=start+900,
                            cpu_start_ns=start//2,cpu_end_ns=start//2+300,
                            nested=[dict(op="sendmsg" if j%2==0 else "recvmsg",
                                         start_ns=start+3*j,end_ns=start+3*j+2,
                                         cpu_start_ns=start//2+j,cpu_end_ns=start//2+j+1)
                                    for j in range(4*count)],missing_reason={}))
    return dict(schema="sys01-s1-diag-v1",mode="diagnostic",variant=variant,session_id=tag,
                clock=dict(v.CLOCK),probe_sha256=probe or pin("test"),
                observer_cost=dict(cpu_ns=3,wall_ns=4,sha256=pin("cost"),missing_reason={}),
                records=records)


class Diagnostic(unittest.TestCase):
    def test_partition(self):
        r=v.diagnostic(trace())
        self.assertTrue(r["provider_complete"])
        self.assertEqual(r["serial_totals"],dict(wall_ns=6300,cpu_ns=2100,residual_ns=4200))
        self.assertFalse(r["adjusted"] or r["cost_evidence"])
        for x in r["records"]:
            q=x["nested"]
            self.assertTrue(q["expected_counts_met"] and q["partition_valid"])
            for k in ("wall_ns","cpu_ns","residual_ns"):
                self.assertEqual(sum(m[k] for m in q["observed"].values())+q["unbracketed_"+k],x[k])

    def test_unknown(self):
        t=trace()
        x=t["records"][0]
        for k in ("provider","cbc","ecb","nested","tx_start_ns"):
            x[k]=None
            x["missing_reason"][k]="absent"
        r=v.diagnostic(t)
        self.assertIsNone(r["serial_totals"])
        self.assertIsNone(r["records"][0]["residual_ns"])
        self.assertIsNone(r["records"][0]["nested"])
        self.assertFalse(r["provider_complete"])

    def test_raw_clock_inversion(self):
        t=trace()
        x=t["records"][0]
        x.update(nested=None,missing_reason={"nested":"off"},tx_end_ns=299)
        r=v.diagnostic(t)
        self.assertIsNone(r["serial_totals"])
        self.assertEqual(r["records"][0]["cpu_ns"],300)
        self.assertIsNone(r["records"][0]["residual_ns"])

    def test_pairs(self):
        plan,data=example()
        data["mode"]=plan["mode"]="tx-diag"
        for x in data["rows"]:
            del x["cpu"],x["sink_ns"],x["dashboard_trace"]
            x.update(probe="timed",tx=trace(x["id"],v.VARIANT[x["arm"][:2]],x["pins"]["smb"]))
        data["rows"][2]["tx"]["records"][0]["dst_mod64"]=16
        v.config(plan)
        d=v.tx_report(v.check_rows(plan,data),plan["pairs"])
        self.assertEqual(d["assumed_serial_residual_ns"],1_668_266_753)
        self.assertEqual(d["diagnostics"]["a"]["raw_minus_assumed_residual_ns"],4200-1_668_266_753)
        self.assertEqual(d["contrasts"][0]["diagnostic_delta_ns"]["cpu_ns"],0)
        self.assertIsNone(d["contrasts"][1]["diagnostic_delta_ns"])
        data["rows"][0]["tx"]["probe_sha256"]=pin("other")
        with self.assertRaises(ValueError):
            v.tx_report(v.check_rows(plan,data),plan["pairs"])

    def test_partial_and_unknown_provider(self):
        t = trace()
        x = t["records"][0]
        x["nested"].pop()
        r = v.diagnostic(t)["records"][0]["nested"]
        self.assertFalse(r["expected_counts_met"])
        self.assertTrue(r["partition_valid"])
        x.update(provider=None,missing_reason={"provider":"unobserved"})
        self.assertFalse(v.diagnostic(t)["provider_complete"])
        x["fallback_ops"]=1
        with self.assertRaises(ValueError):
            v.diagnostic(t)

    def test_coverage(self):
        for bad in ("nest","order","provider","threads","geometry","digest","clock","shape","null",
                    "offset","alignment","nested_cpu","count","cost","negative"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                t=trace()
                x=t["records"][0]
                if bad=="nest": x["nested"][-1]["end_ns"]=901
                if bad=="order": x["nested"].reverse()
                if bad=="provider": x["provider"]="nettle"
                if bad=="threads": x.update(thread_id=None,missing_reason={"thread_id":"absent"})
                if bad=="geometry": x["cbc"]=68
                if bad=="digest": t["probe_sha256"]=None
                if bad=="clock": t["clock"]["cpu"]="CLOCK_REALTIME"
                if bad=="shape": t["records"].pop()
                if bad=="null": x["nested"]=None
                if bad=="offset": x["offset_B"]=80
                if bad=="alignment": x["dst_mod64"]=64
                if bad=="nested_cpu": x["nested"][1]["cpu_start_ns"]=0
                if bad=="count": x["nested"]*=2
                if bad=="cost": t["observer_cost"]["sha256"]=None
                if bad=="negative": x["tx_start_ns"]=-1
                v.diagnostic(t)
