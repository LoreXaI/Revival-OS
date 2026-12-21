# SPDX-License-Identifier: GPL-3.0-or-later
"""Causality, hook eligibility and phase regressions for the closed SATA-02 grid."""
import unittest
if __package__:
    from . import latency as p, sata
else:
    import latency as p
    import sata


class TestTiming(unittest.TestCase):
    def test_scoped_filter(self):
        ops = ["md","usb","peer","passthrough:c","discard:d","flush:f"]
        trial = sata.simulate([(1,x) for x in ops],"oneshot")
        self.assertEqual(trial["counts"]["callback"],len(ops))
        self.assertEqual(trial["counts"]["dispatch"],0)
        self.assertFalse(any(p.observations(trial).values()))

    def test_rearm(self):
        # A standby reply rearms the *model*, unlike qk_first's fixed pair.
        script = [(10,"issue:a"),(11,"issue:b"),(12,"up"),(15,"issue:c")]
        trial = sata.simulate(script,"oneshot",dispatch_ms=2)
        self.assertEqual(p.observations(trial)["notice"],[2,None,None])
        self.assertEqual(trial["counts"]["callback"],3)
        trial = sata.simulate(script,"oneshot",dispatch_ms=0)
        self.assertEqual(p.observations(trial)["notice"],[0,0,0])

    def test_superseded(self):
        events = sata.scenarios(59999)["direct"]
        trial = sata.simulate(events,"oneshot",dispatch_ms=20)
        v = p.observations(trial)
        self.assertEqual(v["notice"],[None])
        self.assertEqual(v["probe"],[1])
        self.assertEqual(v["first"],[30001])
        self.assertEqual(v["confirmed"],[29991])

    def test_replaced(self):
        r = sata.simulate(sata.scenarios(100)["replace"],"oneshot")
        v = p.observations(r)
        self.assertEqual(v["done"],[100])
        for k in ("notice","hint","probe","seen","first"):
            self.assertEqual(v[k],[None])
        self.assertEqual(v["confirmed"],[14898])

    def test_out_of_order(self):
        r = sata.simulate(sata.scenarios(101)["ncq"],"oneshot",dispatch_ms=20)
        v = p.observations(r)
        self.assertEqual(v["first"],[20])
        self.assertEqual(v["notice"],[20,None])
        self.assertEqual(v["done"],[31000,10])
        self.assertEqual(v["seen"],[28899,10])
        self.assertEqual(v["confirmed"],[18])

    def test_bad_evidence(self):
        for key in ("done","counter_seen","ata_after_issue"):
            r = sata.simulate(sata.scenarios(100)["direct"],"oneshot")
            r["issued"]["a"][key] = 99
            with self.assertRaises(ValueError):
                p.observations(r)
        r = sata.simulate(sata.scenarios(100)["silent-pulse"],"oneshot")
        r["changes"][0]["confirmed"] = 60000
        with self.assertRaises(ValueError):
            p.observations(r)

    def test_gate_and_freshness(self):
        expected = {"early":30000,"common_skip":0,"long_inflight":45000,
                    "deadline":0,"blocked_deadline":30000}
        cases = p.witnesses()
        self.assertEqual(len(cases),20)
        for case in cases:
            a,b = (r["observations"] for r in case["pair"])
            self.assertEqual(b["confirmed"][0]-a["confirmed"][0],expected[case["case"]])
            self.assertEqual(b["done"],a["done"])
            self.assertEqual(b["first"],[case["dispatch_ms"]])

    def test_misses(self):
        self.assertIsNone(p.distribution([None])["max_ms"])
        self.assertEqual(p.distribution([None,1,1,3])["n"],3)
        self.assertEqual(p.distribution([None,1,1,3])["missing"],1)
        r = sata.simulate([(1,"up")],"oneshot",cron=0,skipped=tuple(range(30000,180001,30000)))
        self.assertEqual(p.observations(r)["confirmed"],[None])

    def test_matrix_closed(self):
        rows = list(p.summarize(sata.sweep()))
        self.assertEqual(len(rows),102)
        for d,counts in zip(p.DISPATCH,((0,1978,24),(174,1826,2),(364,1638,0),(364,1638,0)),strict=True):
            group = [r for r in rows if r["dispatch_ms"]==d]
            self.assertEqual(sum(r["scripts"] for r in group),2380)
            for key,expected in zip(("earlier","same","later","both_missed","callback"),
                                    (*counts,98,2240),strict=True):
                self.assertEqual(sum(r[key] for r in group),expected)
            self.assertFalse(any(r["newly_seen"] or r["newly_missed"] for r in group))
