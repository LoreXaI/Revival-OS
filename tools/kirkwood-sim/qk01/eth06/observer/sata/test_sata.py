# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
if __package__:
    from . import sata as s
else:
    import sata as s


class TestSata(unittest.TestCase):
    def test_ttl(self):
        for age in (14,15,74,75,76,209,210,299,300,301):
            v=s.thresholds(age,0,0,0)
            self.assertEqual(list(v.values()), [age<15,age<=75,age<=300,age>=210])
        for stamp in (None,101):
            self.assertFalse(any(s.thresholds(100,stamp,stamp,stamp).values()))

    def test_cron(self):
        r=s.simulate([],"full30",cron=16000)
        self.assertIn(44000,r["confirmation_gaps_ms"])
        self.assertFalse(r["log"][1]["ata"])
        self.assertTrue(s.simulate([],"full30",cron=15000)["log"][1]["ata"])

    def test_ncq(self):
        r=s.simulate(s.scenarios(101)["ncq"],"oneshot")
        self.assertEqual(r["counts"]["callback"],2)
        self.assertEqual(r["counts"]["dispatch"],1)
        self.assertEqual(r["issued"]["a"]["counter_seen"],60000)
        self.assertEqual(r["issued"]["b"]["counter_seen"],15000)
        self.assertFalse(r["log"][0]["changed"])
        self.assertEqual(r["log"][0]["known"],"standby")

    def test_lost(self):
        r=s.simulate(s.scenarios(101)["lost"],"oneshot",cron=0)
        self.assertEqual(r["counts"]["dispatch"],0)
        self.assertEqual(r["changes"][0]["confirmed"],30000)
        self.assertEqual(r["issued"]["a"]["counter_seen"],30000)

    def test_expire(self):
        for p in ("light30","oneshot"):
            for fault in ("skipped","failed"):
                r=s.simulate([(1,"up")],p,cron=0,**{fault:[60000]})
                self.assertEqual(r["changes"][0]["confirmed"],90000)
                self.assertIn(90000,r["confirmation_gaps_ms"])

    def test_replace(self):
        r=s.simulate(s.scenarios(100)["replace"],"oneshot",dispatch_ms=2)
        self.assertEqual(r["counts"]["dispatch"],0)
        self.assertNotIn("counter_seen",r["issued"]["a"])
        self.assertNotIn("ata_after_issue",r["issued"]["a"])
        self.assertEqual(r["changes"][0]["generation"],2)

    def test_irrelevant(self):
        for name,n in (("usb",1),("peer-only",2)):
            r=s.simulate(s.scenarios(101)[name],"oneshot",other_iops=10000)
            self.assertEqual(r["counts"]["callback"],1800000+n)
            self.assertEqual(r["counts"]["dispatch"],0)
        for name in ("diagnostic-visible","discard-flush"):
            r=s.simulate(s.scenarios(101)[name],"oneshot")
            self.assertFalse(any(x.get("changed") for x in r["log"]))
            self.assertEqual(r["counts"]["dispatch"],0)

    def test_transient(self):
        for p in s.POLICIES:
            r=s.simulate(s.scenarios(10)["silent-pulse"],p)
            self.assertNotIn("confirmed",r["changes"][0])

    def test_cost(self):
        b,h=[s.simulate([],p,other_iops=10) for p in ("light30","oneshot")]
        f=s.break_even(b,h)
        self.assertEqual(f["divisor"],1800)
        self.assertFalse(any(f["credit_units"].values()))
        self.assertEqual(s.cost_ms(h["counts"],{k:int(k=="callback") for k in s.COSTS}),1800)
        with self.assertRaises(ValueError):
            s.cost_ms(h["counts"],{})
        with self.assertRaises(ValueError):
            s.break_even(s.simulate([],"light30"),h)

    def test_simultaneous(self):
        r=s.simulate([(30000,"issue:a"),(30000,"done:a")],"oneshot",cron=30000)
        self.assertTrue(all(r["log"][0][k] for k in ("thermal","cron","event","changed")))
        self.assertEqual(r["counts"]["guard"],6)

    def test_matrix(self):
        for name,runs in s.sweep():
            for r in runs:
                if name not in ("skip","ata-error","replace"):
                    self.assertLessEqual(max(r["confirmation_gaps_ms"]),44000 if r["policy"]=="full30" else 60000)
                for x in r["issued"].values():
                    if "counter_seen" in x:
                        self.assertTrue(0<=x["counter_seen"]-x["done"]<=30000)
