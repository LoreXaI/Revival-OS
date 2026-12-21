# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile
import unittest
from pathlib import Path

from . import consolidate, handoff, service
from .native import observations
from .parity import M


class MatchedService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = service.report()

    def test_intervals(self):
        for pair in self.report["native_pairs"] + self.report["scalar_pairs"]:
            self.assertEqual(len(pair["delta_units"]), 4)
            self.assertEqual(sum(pair["delta_units"]), pair["delta_1000"])
        self.assertEqual([p["delta_500"] for p in self.report["native_pairs"]], [-139,-193,-231,-173])
        self.assertEqual([p["delta_units"][-1] for p in self.report["native_pairs"]], [39,-66,-79,11])
        self.assertEqual(self.report["median_map_release_ns"], 24409490)
        self.assertEqual(self.report["median_native_call_ns"], 24453092.5)
        self.assertEqual(len(self.report["prior_median_errors"]), 6)
        self.assertLess(self.report["measured_minus_lower_pp"], 0)

    def test_overlapping_stamps(self):
        arms = self.report["native_rows"]
        dma = [r for r in arms if r["callbacks"]]
        self.assertEqual(len(dma), 4)
        self.assertEqual(min(r["callback_to_drain_end_min_ns"] for r in dma), 127605145)
        self.assertEqual(max(r["callback_to_drain_end_min_ns"] for r in dma), 135047070)
        self.assertTrue(all(r["scheduler_ns"] is r["wakeups"] is r["sleep_ns"] is None for r in arms))

    def test_carry_and_late_tail(self):
        x = dict(id="late", reader=dict(begin_ns=0, completed_ns=[100*M, 500*M, 1000*M],
                 stopped_ns=620*M), xor=dict(start_ns=0, end_ns=550*M))
        y = service.contrast(x, x)
        self.assertEqual(y["test_units"], [2,0,0,1])
        self.assertEqual(y["both_returned_ns"], 620*M)
        with self.assertRaises(ValueError):
            service.partition(service.timeline(x), [2,1])

    def test_publication_is_write_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"trial"
            data = dict(service=self.report)
            consolidate.publish(out, data, "1"*40)
            consolidate.verify(out, data)
            with self.assertRaises(FileExistsError):
                consolidate.publish(out, data, "1"*40)
            (out/"service.json").write_text("{}")
            with self.assertRaises(ValueError):
                consolidate.verify(out, data)
            with self.assertRaises(ValueError):
                service.verify(out, service.PINS["v1"])


class Scheduling(unittest.TestCase):
    point = observations()[0]

    def model(self, arm="sleep", **kw):
        return handoff.simulate(self.point, arm, handoff.Scenario(**kw), count=64)

    def test_envelope_and_conservation(self):
        for p in observations():
            self.assertEqual(sum(handoff.stages(p, handoff.Scenario()).values()), round(p["dma"]["wall_ns"]))
        for arm in ("sleep","poll","scalar","do_3"):
            r = self.model(arm, stall_pct=50, switch_ns=3000, dispatch_ns=20000)
            self.assertEqual(sum(r["cpu_ns"].values()), r["host_ns"])
            self.assertEqual(r["drain_end_ns"], r["host_ns"]+r["reader_stall_ns"]+r["reader_service_ns"]+r["idle_ns"])
            for ms, w in r["windows"].items():
                self.assertEqual(w["host_ns"]+w["app_ns"]+w["reader_stall_ns"]+w["idle_ns"], int(ms)*M)
            self.assertEqual(r["callbacks"], r["irqs"])
            self.assertEqual(r["callbacks"]*4, r["maps"])
            self.assertEqual(r["unmaps"], r["maps"])

    def test_poll_or_sleep(self):
        a,b = self.model(), self.model("poll")
        self.assertEqual(a["overlap_ns"], a["engine_ns"])
        self.assertEqual(b["overlap_ns"], 0)
        self.assertEqual(a["body_ns"], b["body_ns"])
        self.assertEqual(b["host_ns"]-a["host_ns"], b["engine_ns"])
        self.assertEqual((a["wake_pairs"], b["wake_pairs"]), (64,0))

    def test_ready_delay_vs_service(self):
        a,b,c = self.model(), self.model(dispatch_ns=50000), self.model(switch_ns=50000)
        self.assertEqual(b["body_ns"], c["body_ns"])
        self.assertEqual(a["host_ns"], b["host_ns"])
        self.assertEqual(c["host_ns"]-a["host_ns"], 64*50000)
        self.assertEqual(a["windows"]["500"]["units"], b["windows"]["500"]["units"])
        self.assertLess(c["windows"]["500"]["units"], b["windows"]["500"]["units"])

    def test_reader_stall(self):
        a,b = self.model(), self.model(stall_pct=100)
        self.assertEqual(a["body_ns"], b["body_ns"])
        self.assertEqual(a["host_ns"], b["host_ns"])
        self.assertEqual(b["reader_stall_ns"], b["engine_ns"])
        self.assertEqual(b["overlap_ns"], 0)
        self.assertLess(b["windows"]["500"]["units"], a["windows"]["500"]["units"])

    def test_tail_and_speed(self):
        a,b = self.model("do_3"), self.model("do_3", tail_ns=M)
        self.assertEqual(a["body_ns"], b["body_ns"])
        self.assertEqual(a["returned_ns"]+M, b["returned_ns"])
        self.assertGreater(self.model("scalar")["body_ns"], a["body_ns"])

    def test_guardrails(self):
        for params in ({"stall_pct":101}, {"speed":0}, {"switch_ns":-1}, {"dispatch_ns":1.5}):
            with self.assertRaises(ValueError):
                self.model(**params)
        with self.assertRaises(ValueError):
            self.model("md")
