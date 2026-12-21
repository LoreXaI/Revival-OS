# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import unittest
if __package__:
    from . import conservative as c, sata
else:
    import conservative as c
    import sata


class Shadow(unittest.TestCase):
    def test_long_inflight(self):
        for d in (0,1,20,250):
            events = [(14999-d,"issue:a"),(15000,"up"),(45000,"done:a")]
            r = sata.simulate(events,"light30",cron=15000,dispatch_ms=d)
            copy0 = copy.deepcopy(r)
            shadow = c.shadow(r)
            self.assertEqual(copy0,r)
            self.assertEqual(shadow["changes"][0]["confirmed"],15000)
            self.assertEqual([(x["t"],x["inflight"],x["delta"]) for x in shadow["checks"][:4]],
                             [(14999,1,0),(15000,1,0),(30000,1,0),(60000,0,1)])
            self.assertFalse(shadow["watch"])

    def test_hidden(self):
        for case in ("diagnostic-visible","discard-flush","silent-pulse","peer-only","usb","lost"):
            r = sata.simulate(sata.scenarios(2)[case],"light30")
            x = c.shadow(r)
            self.assertEqual(x["changes"],r["changes"])
            self.assertFalse(x["cost"]["dispatch"])
            self.assertFalse(x["cost"]["extra_ata"])

    def test_lost_generation(self):
        r=sata.simulate(sata.scenarios(150)["replace"],"light30",dispatch_ms=20)
        x=c.shadow(r)
        self.assertEqual(x["cost"]["dispatch"],0)
        self.assertEqual(x["cost"]["delta"],0)
        self.assertEqual(x["cost"]["inflight"],0)

    def test_no_counter_reset(self):
        r=sata.simulate(sata.scenarios(150)["direct"],"light30",dispatch_ms=250)
        x=c.shadow(r)
        self.assertEqual(x["checks"][0]["delta"],1)
        self.assertEqual(x["checks"][1]["delta"],1)
        self.assertEqual(x["checks"][2]["delta"],0)

    def test_missing(self):
        r=sata.simulate([(1,"issue:r"),(2,"up")],"light30",cron=0,skipped=(30000,60000),
                        end=60000)
        x=c.shadow(r)
        self.assertTrue(x["watch"])
        self.assertNotIn("confirmed",x["changes"][0])

    def test_controls(self):
        for ctrl in c.controls():
            if ctrl["case"]=="blocked_deadline":
                self.assertEqual(ctrl["shadow_ms"],30000)
            else:
                self.assertEqual(ctrl["shadow_ms"],ctrl["light_ms"])

    def test_matrix(self):
        for r in c.matrix():
            self.assertEqual(r["late"]+r["missed"],0)
            self.assertEqual(r["early"]+r["same"]+r["both_missed"],2100)
            self.assertGreater(r["extra_ata"],0)
            self.assertEqual(r["callback"],2240)
