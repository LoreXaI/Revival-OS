# SPDX-License-Identifier: GPL-3.0-or-later
"""Negative parser and instruction controls, no access to any guest."""
import json
from pathlib import Path
import re
import unittest

from build import audit, baseline
from report import LAYOUT, report


def artificial():
    lines = ["RAM2 4613 128 1024"]
    for p,order in enumerate(("0132","2310","1203","3021")):
        for i in (range(8) if p%2==0 else reversed(range(8))):
            for slot in order:
                k = (int(slot)+i)%4
                cpu = (13000000,10000000,9000000,8000000)[k]
                row = [p,i,*LAYOUT[i],k,cpu+100,cpu,0,0,0,0]
                lines.append(" ".join(map(str,row)))
    return ("\n".join(lines)+"\nRAM2 DONE\n").encode()


class RAM2(unittest.TestCase):
    def test_pins(self):
        src = baseline()
        self.assertIn("bool original(", src)
        self.assertIn("bool c4(", src)

    def test_order_and_truncation(self):
        raw = artificial().splitlines()
        for bad in (raw[:-1], raw[:2]+raw[3:], raw[:1]+raw[1:2]+raw[1:2]+raw[3:],
                    raw[:1]+[raw[1].replace(b" 16 ",b" 17 ")]+raw[2:]):
            with self.assertRaises(ValueError):
                report(b"\n".join(bad))

    def test_screen(self):
        self.assertNotIn("primary_screen", report(artificial()))
        self.assertTrue(all(report(artificial(),True)["primary_screen"].values()))
        equal = artificial().replace(b"8000100 8000000",b"9000100 9000000")
        self.assertEqual(report(equal,True)["primary_screen"],{"U32":True,"U32_PLD":False})

    def test_outliers(self):
        for bad in (artificial().replace(b" 0 0 0 0\n", b" 0 1 0 0\n",1),
                    artificial().replace(b"13000100", b"11000000",1)):
            data = report(bad,True)
            self.assertFalse(data["timing_eligible"])
            self.assertFalse(any(data["primary_screen"].values()))
            self.assertEqual(len(data["cpu"]),32)

    def test_machine_code(self):
        here = Path(__file__).parent
        src = (here/"asm.txt").read_text().split("<u32_pld>:\n")[1].split("\n\n")[0]
        words = [int(w,16) for w in re.findall(r"^\s*[0-9a-f]+:\s+([0-9a-f]{8})\s",src,re.M)]
        a = audit(words,"u32_pld")
        self.assertEqual(a["last_hint_B"],4064)
        self.assertEqual(a["equal_loop_slots"],2172)
        first = next(j for j,w in enumerate(words) if w >> 28 == 15)
        for offset in range(30):
            altered = words.copy()
            altered[first+offset] ^= 1
            with self.assertRaises(ValueError):
                audit(altered,"u32_pld")

    def test_forecast(self):
        here = Path(__file__).parent
        bodies = json.loads((here/"build.json").read_text())["body"]
        self.assertEqual([bodies[name]["equal_loop_slots"] for name
                          in ("original","u32","u32_pld")], [2304,1920,2172])


if __name__ == "__main__":
    unittest.main()
