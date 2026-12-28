# SPDX-License-Identifier: GPL-3.0-or-later
"""Check published summaries without the operational adapters."""
from hashlib import sha256
import json
import unittest

from .reevaluate import ROOT
from .resume import HERE
from .transfer import read


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


class Functional(unittest.TestCase):
    def setUp(self):
        if not (ROOT/"custody.json").is_file():
            self.skipTest("separate documentation checkout")

    def test_owner(self):
        data = read(ROOT/"custody.json","abe9553abc5d9e8f14624c9f963329ed48441a1f3853710edd83966b8680e106")
        self.assertEqual(data["excluded_control"]["reason"],"NO_READER")
        runs = data["runs"].values()
        self.assertEqual({r["inputs_sha256"]["custody-v2.c"] for r in runs},
                         {pin(HERE/"custody/custody-v2.c")})
        cases = {c["case"]:c for r in runs for c in r["cases"]}
        self.assertEqual(len(cases),20)
        self.assertEqual(cases["replace"]["final"],"foreign_untouched")
        self.assertNotIn("cancel",cases["replace"]["hook_calls"])
        for name in ("postfail","late","fail"):
            self.assertEqual(cases[name]["final"],"unverified")
        for c in cases.values():
            times=c["from_armed_ms"]
            if "READY" in times:
                self.assertGreaterEqual(times["READY"]-times["ACK"],35000)
            self.assertLessEqual(c["hook_calls"].count("cancel"),1)
            if c["final"]=="cancelled_verified":
                self.assertEqual(c["hook_calls"][-3:],["cancel","post","post"])

    def test_anonymous(self):
        data=json.loads((ROOT/"reader.json").read_bytes())
        self.assertTrue(data["functional_only"])
        self.assertEqual(data["inputs"]["inputs"]["control"],pin(HERE/"reader/keeper.c"))
        self.assertEqual(data["inputs"]["inputs"]["source"],pin(HERE/"reader/reader96.c"))
        self.assertEqual(len(data["veto"]),6)
        for label,target in (("cold",0),("warm",32768)):
            attempts = data["series"][label]
            self.assertEqual("".join(r["arm"] for r in attempts),"NNNSSN")
            for r in attempts:
                self.assertEqual((r["pre_pages"], r["steps"]), (target,128))
        for a,b,c,d in data["space"].values():
            self.assertEqual((a,c),(b,d))
