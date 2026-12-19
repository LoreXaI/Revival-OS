from pathlib import Path
import unittest

from decode import decode
from distribution import summarize
from fixture import generate


class Capture(unittest.TestCase):
    def setUp(self):
        self.text = Path(__file__).with_name("synthetic.txt").read_text()

    def test_synthetic(self):
        self.assertEqual(self.text.splitlines(), list(generate()))
        rows = list(decode(self.text))
        self.assertEqual(rows[0]["entry_to_rearm_ns"], 1050)
        self.assertEqual(rows[0]["last_read_to_rearm_ns"], 180)
        self.assertIs(rows[1]["complete_done"], False)
        self.assertEqual(rows[1]["rearm_ns"], 21050)
        self.assertEqual(rows[2]["complete_done"], None)
        summary = summarize(rows)
        self.assertEqual(set(summary["no_rearm"]), {"zero", "tx", "refill", "budget", "both"})
        self.assertEqual(summary["saved"], sum(g["n"] for g in summary["groups"]))
        self.assertEqual(summary["lost"], 0)

    def test_pages(self):
        lines = list(generate())
        lines[0] = "t0-v1 1 8 8 0 0"
        lines.insert(5, lines[0])
        self.assertEqual(len(list(decode("\n".join(lines)))), 8)
        lines[5] = "t0-v1 1 9 9 0 0"
        with self.assertRaises(ValueError):
            list(decode("\n".join(lines)))

    def test_reject(self):
        with self.assertRaises(ValueError):
            list(decode(self.text, source="physical"))
        for old, new in (("8 8 0 0", "8 8 0 1"), ("8 8 0 0", "9 8 1 0"),
                         ("10900", "10990"), ("10270", "10229"), ("20130", "0"),
                         ("4 64 64 0", "4 64 63 0"), ("31100", "0"), (" 0 zero", "")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                list(decode(self.text.replace(old, new, 1)))


if __name__ == "__main__":
    unittest.main()
