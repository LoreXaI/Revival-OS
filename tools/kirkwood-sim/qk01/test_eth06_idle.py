# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from eth06.observer import sweep
from eth06.observer.idle import reduce, replay

BASE=sweep.ROOT/"eth06"
HERE=BASE/"idle-v1"

class Idle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.traces=json.loads((HERE/"traces.json").read_bytes())
        cls.result=json.loads((HERE/"replay.json").read_bytes())

    def test_exact(self):
        raw=(BASE/"observer-v2/ordinary.json").read_bytes()
        meta=json.loads((HERE/"inputs.json").read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(),meta["lab_sha256"]["ordinary"])
        self.assertEqual(self.result,replay.report(self.traces,json.loads(raw)))
        self.assertEqual(self.result["target"],[222,129])
        self.assertEqual(self.result["checks"],200)
        self.assertFalse(self.result["physical_cpu_transfer"])

    def test_reject_scope(self):
        for k,bad in (("fit_allowed",True),("physical",True),("fields",[])):
            with self.assertRaises(ValueError):
                replay.check({**self.traces,k:bad})

    def test_invalid_archive(self):
        for mutate in (lambda x:x["creation_deltas"].pop(),lambda x:x["marker_ns"].reverse(),
                       lambda x:x["birth_bins"]["thermal"].pop(),
                       lambda x:x["windows"]["300"]["thermal"].reverse(),
                       lambda x:x["exec_by_service"]["thermal"].clear(),
                       lambda x:x["cycles"][0].clear(),
                       lambda x:x["exit_codes"].update({"revival-storage-health/1":1}),
                       lambda x:x.pop("birth_bins")):
            data=deepcopy(self.traces)
            mutate(data["cases"]["full"])
            with self.assertRaises(ValueError):
                replay.check(data)

    def test_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("console","events"):
                (Path(d)/name).touch()
            with self.assertRaisesRegex(ValueError,"shutdown"):
                reduce.analyze(Path(d),0)
        data=deepcopy(self.traces)
        data["cases"].pop("empty")
        with self.assertRaisesRegex(ValueError,"design"):
            replay.check(data)

    def test_reused(self):
        data=deepcopy(self.traces)
        data["cases"]["full2"]=data["cases"]["full"]
        with self.assertRaisesRegex(ValueError,"duplicate"):
            replay.check(data)

    def test_clock_batches(self):
        for name,row in self.result["phases"].items():
            c=self.traces["cases"][name]
            bins,_=replay.playback(c)
            expected=[sum(v) for v in zip(*c["birth_bins"].values(),strict=True)]
            self.assertEqual(expected,bins)
            self.assertEqual(290,row["n"])

    def test_adjacent(self):
        bins=[0]*7+[222,0,0,129,0]
        self.assertEqual(2,replay.phase(bins,222,129)["exact"])
        self.assertEqual(0,replay.phase(bins+[7],222,7)["exact"])
        with self.assertRaises(ValueError):
            replay.phase(bins[:10],0,0)

    def test_actuator_and_schedule(self):
        row=self.result["cycles"]["full"]
        self.assertEqual(row["n"],row["checked"]+row["cached"])
        self.assertTrue(all(row["command_by_births"][key]>0 for key in ("35/15","35/31")))
        self.assertEqual(0,self.result["totals"]["only-ssh"]["300"][0])
        self.assertGreater(self.result["totals"]["auto-only-web"]["300"][0],
                           self.result["totals"]["only-web"]["300"][0])
