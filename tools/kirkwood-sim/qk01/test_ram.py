# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic clocks exercise the contract, never hardware timings."""
import unittest
if __package__:
    from .ram import study, evidence, sustain
else:
    from ram import study, evidence, sustain


def samples(source=study):
    rows = []
    for i, step in enumerate(source.plan()["steps"]):
        args = {k:v for k, v in step.items() if k != "id"}
        count = step["total_MiB"] * study.MIB
        t = i*1_000_000_000
        wall = (i//12 + 1)*100_000_000
        rows.append(dict(schema="qk-ram-v1", **args, verified=True,
                         passes=count//(step["size_KiB"]*1024),
                         logical_B=count, traffic_B=count*(1+(step["operation"] == "copy")),
                         start_ns=t, end_ns=t+wall, wall_ns=wall, cpu_ns=wall-1,
                         minflt=0, majflt=0, nvcsw=1, nivcsw=2))
    return rows


class TestRam(unittest.TestCase):
    def test_three_rotations(self):
        rows = samples()
        result = study.reduce(rows)
        self.assertEqual(len(result["cells"]),12)
        for cell in result["cells"]:
            self.assertEqual(cell["n"],3)
            self.assertEqual(cell["logical_MiB_s"],160)
            self.assertEqual(cell["logical_traffic_MiB_s"],320 if cell["operation"]=="copy" else 160)
            self.assertEqual(cell["context_switches"],9)
        self.assertIsNone(result["measured_dram_MiB_s"])
        self.assertEqual(evidence.reduce(evidence.compact("ram",rows)), result)
        self.assertFalse(result["fit_allowed"])
        for size in study.SIZES:
            self.assertEqual({i%3 for i,r in enumerate(rows)
                              if r["size_KiB"]==size and r["operation"]=="read"}, {0,1,2})

    def test_confirmation(self):
        rows = samples(sustain)
        self.assertEqual(len(rows), 9)
        result = evidence.compact("sustain", rows)
        self.assertEqual(evidence.reduce(result), sustain.reduce(rows))
        with self.assertRaises(ValueError):
            evidence.compact("ram", rows)
        result["samples"][1][0] = 0
        with self.assertRaises(ValueError):
            evidence.reduce(result)

    def test_exclude_mismatched_cases(self):
        for delta in [{"logical_B":1}, {"traffic_B":2}, {"end_ns":2}, {"majflt":1},
                      {"cpu_ns":True}, {"passes":0}, {"verified":False}, {"unknown":1},
                      {"start_ns":1,"end_ns":100_000_001}, {"seed":1}]:
            rows = samples()
            rows[1].update(delta)
            with self.assertRaises(ValueError):
                study.reduce(rows)
        with self.assertRaises(ValueError):
            study.reduce(samples()[:-1])
        with self.assertRaises(ValueError):
            study.unique([("operation","copy"),("operation","read")])
