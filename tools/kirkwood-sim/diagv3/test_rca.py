from pathlib import Path
import json
import unittest

from diagv3.rca.gate import decision
from diagv3.rca.proof import BLOCK, classify


class Recovery(unittest.TestCase):
    def setUp(self):
        self.body = """[2/2] [UU]
RETRY-BEGIN sdb 32768
I/O error, dev sdb, sector 34816 op 0x0:(READ)
sdb3: rescheduling sector 32768
redirecting sector 32768 to other mirror: sdc3
Result: hostbyte=0x00 driverbyte=DRIVER_OK cmd_age=0s
Sense Key : 0xb
REDIRECT-OK
DEGRADED-OK
RECOVER-READ
""" + (BLOCK+"  /tmp/got\n") * 5 + """RR-RETURN
Pass 5:
FINISH rc=0
System halted instead
"""

    def test_isolation(self):
        self.assertEqual(decision(classify(self.body, True), True), "md-read-recovery")
        for noise in ("bad DSA", "ABORT operation complete"):
            self.assertEqual(decision(classify(noise+"\n"+self.body, True), True),
                             "controller-diagnostic-only")
        self.assertEqual(decision(classify(self.body.replace("0x00","0x03"), True), True),
                         "unclassified-error")

    def test_no_partial_success(self):
        for old,new in (("sdc3","sdb3"),("RECOVER-READ",""),(BLOCK,"0"*64),
                        ("FINISH rc=0",""),("Pass 5:","Oops: 5\nPass 5:")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                classify(self.body.replace(old,new,1), True)

    def test_paired_controller(self):
        ev = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/diag-v3/v1"
        rows = json.loads((ev/"rca.json").read_bytes())["results"]
        a,b = rows[-4:-2]
        self.assertEqual(a["pins"]["start.json"], b["pins"]["start.json"])
        self.assertEqual(dict(a["options"],controller=b["options"]["controller"]), b["options"])
        self.assertNotEqual(a["options"]["controller"],b["options"]["controller"])
        self.assertEqual(decision(a, True), "controller-diagnostic-only")
        self.assertEqual(decision(b, True), "md-read-recovery")
        self.assertFalse(json.loads((ev/"result.json").read_bytes())["scope"]["md_fault_attributed"])

    def test_reference_signature_and_no_spare_admission(self):
        ev = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/diag-v3/v1"
        controls = json.loads((ev/"spare.json").read_bytes())
        ref,trial = (controls[n] for n in ("ref_disk","spare_lsi"))
        self.assertNotEqual(ref["options"]["kernel"],trial["options"]["kernel"])
        self.assertEqual(ref["elf"]["sym_hipd.o"],trial["elf"]["sym_hipd.o"])
        for row in (ref,trial):
            self.assertIn("e5d01214",row["exception"]["assembly"][0])
            self.assertEqual(row["exception"]["address"],"00a30614")
        for row in controls.values():
            self.assertFalse(row["admissible"])
            self.assertIsNone(row["second_error_observed_by_guest"])
