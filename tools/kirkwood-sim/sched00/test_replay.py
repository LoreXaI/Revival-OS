"""Protect historical controls and the distinction between active and progressing."""
import json
import unittest
from . import replay as r


class Review(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((r.HERE/"samples.json").read_bytes())

    def test_accounting(self):
        result=r.report(self.data)
        self.assertEqual(result,json.loads((r.HERE/"results.json").read_bytes()))
        self.assertEqual(sum(map(len,result["guest"])),30)
        for group in result["guest"][2:]:
            a,b,c=sorted(group,key=lambda x:x["arrival_ms"])
            self.assertLess(max(v["raid_MiB_s"] for v in group)/min(v["raid_MiB_s"] for v in group),1.03)
            self.assertEqual(b["reader"]["active"],64)
            self.assertEqual(b["reader"]["mirror_equivalent_MiB"][1],0)
            self.assertGreater(a["reader"]["mirror_equivalent_MiB"][1],20)
            self.assertGreater(a["reader"]["p50_p95_p99_max_ms"][1],
                               b["reader"]["p50_p95_p99_max_ms"][1]*2)
            for x in group:
                self.assertEqual(sum(x["reader"]["mirror_equivalent_MiB"]),127.9375)
        for slots in result["sim08"].values():
            self.assertEqual(slots["None"]["native"],slots["None"]["carry"])
            self.assertGreater(slots["32"]["native"]["peak100_MiB"],slots["32"]["carry"]["peak100_MiB"])
        room=result["constant_cost"]
        self.assertGreater(min(room["32"]["residual_points_at_control"]),0)
        self.assertLess(max(room["48"]["residual_points_at_control"]),0)

    def test_changed_module(self):
        self.data["boots"][0]["inputs"]["kit"]["raid1.ko"]="other"
        with self.assertRaises(ValueError):
            r.guest(self.data["boots"])

    def test_missing_sector(self):
        self.data["boots"][0]["rows"][0]["stop"][1][2]-=1
        with self.assertRaises(ValueError):
            r.guest(self.data["boots"])

    def test_unmatched_read(self):
        self.data["boots"][2]["rows"][0]["span"][3]=0
        with self.assertRaises(ValueError):
            r.guest(self.data["boots"])

    def test_missing_read(self):
        self.data["ctr"][0]["deliveries_ns"].pop()
        with self.assertRaises(ValueError):
            r.service(self.data["ctr"])

    def test_complete_order(self):
        self.data["boots"][2]["rows"].reverse()
        with self.assertRaises(ValueError):
            r.guest(self.data["boots"])
