# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
import json
import unittest
from report import ROOT, replay


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base=ROOT/"wiki/docs/testing/evidence/sys-01/v1"
        cls.traces=json.loads((base/"traces.json").read_bytes())
        cls.result=json.loads((base/"results.json").read_bytes())

    def test_exact(self):
        self.assertEqual(self.result,replay(self.traces))
        self.assertEqual(self.result["windows"],80)
        self.assertFalse(self.result["promotion"])

    def test_corruption(self):
        for alter in (lambda d:d.update(fit_allowed=True),lambda d:d.update(physical=True),
                      lambda d:d["cases"].pop("ref-a"),
                      lambda d:d["cases"].update({"ref-b":d["cases"]["ref-a"]}),
                      lambda d:d["pins"]["both"].clear()):
            data=deepcopy(self.traces)
            alter(data)
            with self.assertRaises((ValueError, KeyError)):
                replay(data)

    def test_coverage(self):
        for alter in (lambda c:c["creation_deltas"].pop(),lambda c:c.pop("cycles"),
                      lambda c:c["cycles"][0].__setitem__(1,15),
                      lambda c:c["web_cycles"]["patterns"][0].__setitem__(1,8),
                      lambda c:c["subtrees"].clear(),
                      lambda c:c["exit_codes"].update({"revival-web-tls/1":1})):
            data=deepcopy(self.traces)
            alter(data["cases"]["both-a"])
            with self.assertRaises(ValueError):
                replay(data)
