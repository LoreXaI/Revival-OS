# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline controls. No launches, local media or private archive required."""

import unittest
from hashlib import sha256

from . import storage as s


def synthetic(early):
    t = 0
    sectors = 0
    written = 0
    flush = 0

    def edge():
        block = [0] * 17
        block[2], block[6], block[15] = sectors, written, flush
        return {
            "ns": t,
            "pages": [0, 0, 0],
            "sdb": block,
            "cpu": [0] * 10,
            "KiB": [89536] + [0] * 9,
        }

    def item(name, i, k):
        nonlocal t, sectors, written, flush
        t += 100
        pre = edge()
        start = t + 1
        spec = s.STEPS[name]
        count = spec[2]
        t += count + 2
        n = {"A": 8, "B": 1}.get(k, 0)
        if n:
            written += count * 2048
            flush += n
        elif name not in ("warm", "tail", "reuse"):
            sectors += count * 2048
        return {
            "pre": pre,
            "post": edge(),
            "start_ns": start,
            "end_ns": t,
            "last_io_ns": t - 1,
            "step_ns": [1] * count,
            "syncs": n,
            "file": spec,
            "cpu_ns": 1,
            "policy": k,
            "trial": i,
        }

    rows = []
    for i, k in enumerate(s.ORDER):
        for name in s.NAMES if early else ("cold", "scan", "reuse", "warm", "tail"):
            rows.append(item(name, i, k if name == "scan" else "N"))
    for i, k in enumerate("ABBA"):
        rows.extend([item("write", i, k), item("verify", i, "V")])
    t += 1
    return {"phases": rows, "final": edge()}


class StorageTest(unittest.TestCase):
    def test_plans(self):
        md = (s.HERE / "STORAGE.md").read_bytes()
        for heading, digest in (
            (b"\n## Risultati", s.INITIAL),
            (b"\n## Confronto finale", s.SHIFT),
        ):
            self.assertEqual(sha256(md.split(heading)[0]).hexdigest(), digest)

    def test_equal_dose_and_timing(self):
        for early in (True, False):
            sample = synthetic(early)
            v = s.run(sample, early, 96)
            self.assertEqual([x["read_B"] for x in v["reads"]], [152 << 20] * 8)
            self.assertEqual([x["flush"] for x in v["writes"]], [8, 1, 1, 8])
            self.assertEqual(v["reads"][0]["max_ns"], 1)
            self.assertGreater(v["reads"][0]["incl_probes_max_ns"], 1)
            self.assertRaises(ValueError, s.run, sample, not early, 96)

    def test_reject_broken_guarantees(self):
        for index, key, value in (
            (40, "syncs", 1),
            (44, "syncs", 0),
            (0, "step_ns", []),
            (2, "policy", "S"),
        ):
            sample = synthetic(True)
            sample["phases"][index][key] = value
            self.assertRaises(ValueError, s.run, sample, True, 96)
        sample = synthetic(True)
        sample["phases"][0]["pre"]["pages"][0] = 1
        self.assertRaises(ValueError, s.run, sample, True, 96)
        self.assertRaises(ValueError, s.decode, "M4 FAIL 10 5")

    def test_tick_and_sector_accounting(self):
        row = synthetic(True)["phases"][0]
        row["post"]["cpu"] = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        d = s.delta(row["pre"], row["post"])
        self.assertEqual(d["read_B"], 24 << 20)
        self.assertEqual(d["busy_ticks"], 1 + 2 + 3 + 6 + 7 + 8)
        self.assertEqual(d["iowait_ticks"], 5)
        self.assertRaises(ValueError, s.delta, row["post"], row["pre"])
