# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .__main__ import ARMS, COUNT, READ, S12, compare, offer, scales


def sample():
    return dict(source_kind="physical",provenance=S12, diagnostic=[],
                pairs=[dict(pair_id=str(i),**{arm:dict(worker_cpu_ns=cpu,run_id=f"r12-{arm}-{i}",
                             smb_bytes=48*1024**2,active_get_ns=20*10**9,duration_ns=60*10**9)
                          for arm,cpu in zip(ARMS,(7*10**9,3*10**9))}) for i in range(3)])


class Tests(unittest.TestCase):
    def test_isolate_diagnostic(self):
        data = sample()
        initial = scales(data)
        data["diagnostic"].append({"thread_cpu_ns":10**14})
        self.assertEqual(scales(data),initial)
        data["pairs"][0]["software"]["run_id"] = "r13-2"
        with self.assertRaises(ValueError):
            scales(data)

    def test_locked_and_boundary(self):
        p = scales(sample())["0"]
        for group in (1,3):
            for cost in ARMS:
                events,horizon = offer(p,"software",cost,group,"locked",402000)
                a = compare(events,horizon,0)
                b = compare(events,horizon,100)
                self.assertTrue(a["valid"] and b["valid"])
                self.assertGreater(a["c2_minus_c1_ns"],0)
                self.assertLess(b["c2_minus_c1_ns"],0)
                self.assertEqual(a["c2_bytes"],COUNT*READ)
                self.assertEqual(a["c1_producer_ns"],COUNT*p[cost]["cpu_ns"])
                self.assertEqual(a["c2_producer_ns"],a["c1_producer_ns"])
