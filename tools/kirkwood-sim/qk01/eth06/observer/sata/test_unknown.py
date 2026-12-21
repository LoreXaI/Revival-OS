# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic SYS-01 wake decisions. No probes or device files."""
from dataclasses import replace
import unittest

if __package__:
    from . import unknown as m
else:
    import unknown as m

ZERO = (0,0,0,0,0)
READ = (1,0,0,0,0)
BASE = m.Drive((0,5,"v5"),ZERO,m.S,1000)


def step(previous,t,answer,stats=ZERO,**kw):
    return m.observe(previous,t,answer,stats,remember=True,**kw)


def recovery(t=1060,stats=ZERO):
    u,_=step(BASE,1030,m.U)
    return step(u,t,m.P,stats)


class Wake(unittest.TestCase):
    def test_grid(self):
        cases=list(m.matrix())
        self.assertEqual(len(cases),30)
        for c in cases:
            a,b=c["original"],c["variant"]
            if c["path"]=="SP":
                self.assertEqual(a,b)
                self.assertEqual(a[-1]["observed_wakes"],1)
                continue
            self.assertEqual(a[0],b[0])
            self.assertEqual((a[0]["attempts_delta"],a[0]["protection_attr"]),(0,None))
            self.assertEqual(a[1]["observed_wakes"],0)
            self.assertEqual(b[1]["observed_wakes"],1)
            self.assertEqual(b[1]["last_wake_cause"],"block-io" if c["activity"]=="second" else "unknown")
            self.assertTrue(b[1]["member_wake"])
            self.assertEqual(b[1]["attempts_delta"],1)
            self.assertEqual(a[1]["attempts_delta"],int(c["initial_smart_age_s"] is None or
                             c["initial_smart_age_s"]==2200 and c["activity"]=="second"))

    def test_no_extension(self):
        u,_=step(BASE,1030,m.U)
        u,_=step(u,1060,m.U)
        self.assertEqual(u.standby_at,1000)
        self.assertTrue(step(u,1075,m.P)[1]["bridged"])
        self.assertFalse(step(u,1076,m.P)[1]["bridged"])
        self.assertTrue(step(BASE,1100,m.P)[1]["resumed"])  # direct path remains distinct
        u,f=step(u,1074,m.P)
        self.assertTrue(f["cache_hit"])
        self.assertFalse(f["bridged"])
        self.assertEqual(u.probe_at,1060)
        self.assertEqual(u.standby_at,1000)

    def test_counter_and_probe(self):
        u,_=step(BASE,1030,m.U)
        self.assertTrue(step(u,1031,m.P,READ)[1]["bridged"])
        for stats in ((0,0,1,0,0),(0,0,0,1,0),(0,0,0,0,1)):
            _,flags=step(u,1031,m.P,stats)
            self.assertFalse(flags["natural_io"])
            self.assertTrue(flags["cache_hit"])
        self.assertEqual(recovery(stats=(0,1,0,0,0))[0].wake_cause,"block-io")

    def test_identity_and_binding(self):
        u,_=step(BASE,1030,m.U)
        for key in ((0,6,"v6"),(0,5,"w-other"),(1,5,"v5")):
            s,f=step(u,1060,m.P,READ,identity=key)
            self.assertTrue(f["reset"])
            self.assertFalse(f["bridged"] or f["natural_io"])
            self.assertEqual(s.wakes,0)
        for updates in (dict(binding=None),dict(power_probes=999),dict(wakes=9),
                        dict(attempts=9),dict(standby_at=1031),dict(probe_at=1031)):
            self.assertFalse(step(replace(u,**updates),1060,m.P)[1]["bridged"])
        with self.assertRaises(ValueError):
            step(u,1060,m.P,identity=(0,0,"v0"))
        h,_=step(u,1040,m.H)
        self.assertFalse(step(h,1050,m.P)[1]["bridged"])

    def test_unknown_never_uses_smart(self):
        u,f=step(BASE,1030,m.U,READ)
        d=m.decision(u,f,1030,hot=True,failed=True,timeout=True)
        self.assertFalse(d["attempt"])
        result=m.outcome(u,d,1030,1020)
        self.assertIsNone(result["protection_attr"])
        self.assertEqual(result["cache_stamp"],1020)

    def test_retry_maintenance_priority(self):
        s,f=recovery()
        for retry in (29,30):
            d=m.decision(s,f,1060,stamp=900,last_attempt=1060-retry)
            self.assertEqual(d["attempt"],retry>=30)
        for extra in ({},{"hot":True},{"timeout":True},{"failed":True}):
            d=m.decision(s,f,1060,stamp=700,last_attempt=700,maintenance=True,**extra)
            self.assertFalse(d["member_wake"])
            self.assertEqual(d["attempt"],bool(extra))
        direct,obs=step(BASE,1060,m.P)
        self.assertTrue(m.decision(direct,obs,1060,maintenance=True)["member_wake"])
        self.assertFalse(m.decision(s,f,1060,timer_attempted=True,hot=True)["attempt"])
        s,f=recovery(stats=READ)
        for age in (209,210):
            d=m.decision(s,f,1060,maintenance=True,stamp=1060-age)
            self.assertEqual(d["attempt"],age>=210)

    def test_source_574_and_bounds(self):
        s,f=recovery()
        f=dict(f,bridged=False)
        for age in (75,76):
            d=m.decision(s,f,1060,stamp=700,raid_io_at=1060-age,native_until=1200)
            self.assertEqual(d["attempt"],age<=75)
            self.assertEqual(d["reason"],"io-due-or-resumed" if age<=75 else "quiet")
        self.assertTrue(m.decision(s,f,1060,stamp=700,native_until=1060)["attempt"])
        for age in (299,300,301):
            d=m.decision(s,f,1060,stamp=1060-age,native_until=1200)
            self.assertEqual(m.outcome(s,d,1060,1060-age)["within_300s"],age<=300)
        for age in (1799,1800):
            d=m.decision(s,dict(f,natural_io=True),3000,stamp=3000-age,action="sample")
            self.assertEqual(d["attempt"],age>=1800)

    def test_no_replay_after_unknown_on_smart(self):
        s,f=recovery()
        d=m.decision(s,f,1060)
        x=m.outcome(s,d,1060,900,m.U)
        self.assertEqual((x["attempts_delta"],x["acquisitions_delta"]),(1,0))
        u=m.commit(s,x)
        self.assertEqual(u.power,m.U)
        self.assertEqual(u.wakes,1)
        p,flags=step(u,1090,m.P,READ)
        self.assertEqual(p.wakes,1)
        self.assertFalse(flags["bridged"])
        self.assertFalse(m.decision(p,flags,1090,stamp=900,last_attempt=1060)["attempt"])

    def test_missing_memory(self):
        u,_=step(BASE,1030,m.U,memory_ok=False)
        self.assertEqual(u.power,m.U)
        self.assertFalse(step(u,1060,m.P)[1]["bridged"])

    def test_replacement(self):
        r=m.run("SUP","first",5,"thermal",True,replacement=True)[-1]
        self.assertEqual((r["observed_wakes"],r["why"]),(0,"missing"))
        self.assertFalse(r["bridged"])

    def test_second_unknown_and_first_io(self):
        u,_=step(BASE,1030,m.U,READ)
        u,_=step(u,1050,m.U,READ)
        p,f=step(u,1075,m.P,READ)
        self.assertTrue(f["bridged"])
        self.assertEqual(p.wake_cause,"unknown")
        self.assertEqual(p.last_activity,1030)
        self.assertEqual(p.wakes,1)
        self.assertEqual(p.power_probes,3)
