import unittest
from reader import parse


def wire(mode="paced", miss=None):
    n,period = (128,40_000_000) if mode=="paced" else (1024,0)
    lines = ["START 1", f"md-read-load96-v1 {mode} 0 {n} {n} 1000000"]
    end = 0
    for i in range(n):
        due = period*i if period else end
        if miss == i:
            lines.append(f"{i} {due} {due+period} -1 1")
        else:
            end = due+1_001
            lines.append(f"{i} {due} {due+1} {end} 0")
    return ("\n".join(lines)+f"\nDONE {end//1_000_000+1}\n").encode()


class Reader(unittest.TestCase):
    def test_completed(self):
        for mode in ("paced","continuous"):
            data = parse(wire(mode),mode)
            self.assertTrue(data["all_completed"])
            self.assertEqual(data["response_ns"]["p99"],1001)
            self.assertEqual(data["pread_ns"]["maximum"],1000)

    def test_idle_slot(self):
        data = parse(wire(miss=4),"paced")
        self.assertFalse(data["all_completed"])
        self.assertEqual(data["missed"],1)
        self.assertEqual(data["pread_ns"]["n"],127)

    def test_bounds(self):
        raw = wire()
        for bad in (raw[:-12],raw.replace(b"0 0 1 1001",b"1 0 1 1001"),raw.replace(b"DONE 5081",b"DONE 5000")):
            with self.assertRaises(ValueError):
                parse(bad,"paced")
