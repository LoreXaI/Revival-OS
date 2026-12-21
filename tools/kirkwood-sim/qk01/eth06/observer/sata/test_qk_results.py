# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic regressions for the fixed QK-01 read-only workload."""
from unittest import TestCase

if __package__:
    from . import qk_results as r
else:
    import qk_results as r


def fixture(label):
    profiles={
        "base":    [6,0,6,6,0,6,0,0,0,0,0,0],
        "other":   [262,0,262,262,0,262,0,0,0,0,0,0],
        "inquiry": [262,0,263,262,1,263,0,0,0,0,0,0],
        "first":   [278,0,279,262,1,279,0,1,0,0,100,0],
        "second":  [294,0,280,262,1,295,0,1,1,1,100,200],
        "raid":    [326,16,280,262,1,311,0,1,1,1,100,200],
    }
    if label=="io21a":
        profiles["first"] =[278,0,279,262,17,279,0,0,0,0,0,0]
        profiles["second"]=[294,0,295,262,17,295,0,0,1,0,0,200]
        profiles["raid"]  =[326,16,311,262,33,311,0,0,1,0,0,200]
    text=""
    for stage,row in profiles.items():
        if label[2]=="0":
            row=[0]*12
        if label[2]=="1":
            for k in (0,1,5):
                row[k]=0
        text+=stage+" "+" ".join(map(str,row))+"\n"
        if stage in r.READS:
            text+=f"time {stage} {1000+r.LABELS.index(label)} 400\n"
    return text


def evidence():
    return dict(schema="sata02-qk-reads-v1",shared=r.INPUTS,cases={
        k:dict(init_sha256=r.INIT[k[2:4]],console_sha256=r.digest(k.encode()),
               events_sha256=r.digest(fixture(k).encode()),events=fixture(k)) for k in r.LABELS})


class TestResults(TestCase):
    def bad(self, stage, field, value, label="io20a"):
        lines=fixture(label).splitlines()
        i=next(i for i,s in enumerate(lines) if s.startswith(stage+" "))
        parts=lines[i].split()
        parts[1+r.FIELDS.index(field)]=str(value)
        lines[i]=" ".join(parts)
        with self.assertRaises(ValueError):
            r.reduce_case(label,"\n".join(lines)+"\n")

    def test_summary(self):
        result=r.report(evidence())
        self.assertFalse(result["fit_allowed"])
        self.assertEqual(result["cases"]["io20a"]["loops"]["total"],
                         {"wall_ns":4016,"process_cpu_ns":1600})
        self.assertEqual(result["replicate_span_ns"]["0"]["total"]["wall_ns"],4)
        self.assertEqual(result["all_cross_deltas_ns"]["2_minus_1"]["total"]["wall_ns"],[4,12])
        self.assertEqual(result["cases"]["io21a"]["at_last_snapshot"]["detached"],0)

    def test_inactive(self):
        self.bad("base","issue",1,"io00a")
        self.bad("other","bio",1,"io10a")

    def test_inquiry(self):
        self.bad("inquiry","ignored",0)

    def test_stale(self):
        self.bad("first","ignored",1,"io21a")
        self.bad("second","detached",1,"io21a")

    def test_waiting_worker(self):
        self.bad("first","delivered0",0)
        self.bad("second","detached",0)
        self.bad("second","detached",-1)

    def test_repeated_delivery(self):
        self.bad("raid","delivered1",2)
        self.bad("raid","lag0_ns",123)

    def test_raid_activity_after_detach(self):
        self.bad("raid","md_bio",0)
        self.bad("raid","issue",281)
        self.bad("raid","complete",310)
        self.bad("raid","bio",310)
        self.bad("raid","errors",1)

    def test_bad_frame(self):
        raw=fixture("io20a")
        for text in (raw[:-1],raw+"\n",raw.replace("time raid","time first"),
                     raw.replace("1004","0"),raw.replace("1004","1004 1")):
            self.assertRaises(ValueError,r.parse,text)

    def test_cohort(self):
        data=evidence()
        data["cases"].pop("io21a")
        self.assertRaises(ValueError,r.report,data)
        data=evidence()
        data["cases"]["io00a"]=data["cases"]["io00b"]
        self.assertRaises(ValueError,r.report,data)
        data=evidence()
        data["cases"]["io20b"]["init_sha256"]=r.INIT["21"]
        self.assertRaises(ValueError,r.report,data)
        data=evidence()
        data["cases"]["io00a"]["events"]+="0"
        self.assertRaises(ValueError,r.report,data)

    def test_boot_errors(self):
        for fault in ("QK_ERR","Kernel panic","Oops:","BUG:","WARNING:","Call trace:","I/O error"):
            self.assertRaisesRegex(ValueError,"abnormal boot",r.boot,fault.encode())
