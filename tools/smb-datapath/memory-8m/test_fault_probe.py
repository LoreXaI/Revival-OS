"""Anonymous synthetic counters. Optional replay of local K5 wire and CPU evidence."""
import json
import os
from pathlib import Path
import unittest

import fault_probe as p


class TestProbe(unittest.TestCase):
    def test_partition(self):
        rows = [[100, 5, 6, 102], [107, 12, 12, 109], [110, 0, 3, 113]]
        result = p.faults(rows, 0)
        self.assertEqual(result["process_span"], 13)
        self.assertEqual(result["process_inside_brackets"], 7)
        self.assertEqual(result["process_between_brackets"], 6)
        self.assertEqual(result["thread_inside_brackets"], 4)
        self.assertEqual(result["thread_full_histogram"], {1: 1, 0: 1})
        for row in ([100, 5, 6, 116], [113, 1, 4, 115], [114, 7, 5, 118]):
            with self.assertRaises(ValueError):
                p.faults(rows+[row], 0)

    def test_strict(self):
        for raw in (b"", b"12,14,1,122960,3,0\n", b"12,14,1,122960,3,0,1,1,1,1,0,0,0,-1\n",
                    b"12,14,1,122960,3,0,1,1,1,1,0,0,0,0\n"):
            with self.assertRaises(ValueError):
                p.reduce_probe(lambda *args: {}, raw, {}, {}, "software")

    @unittest.skipUnless(os.getenv("B1_PROBE_REPLAY"), "optional private 8-case observer replay")
    def test_local_replay(self):
        root = Path(os.environ["B1_PROBE_REPLAY"]).resolve()
        diag = p.load(root.parent)
        original = diag.REDUCER["reduce_timing"]
        cases = sorted(root.glob("case-*"))
        self.assertEqual(len(cases), 8)
        for folder in cases:
            info = json.loads((folder / "proof.json").read_text())
            result = json.loads((folder / "result.json").read_text())
            raw = None
            if result["timing"]:
                lines = (folder / "aead.csv").read_bytes().splitlines()
                raw = b"".join(line+f",{3*i},0,1,{3*i+2},0,0,0,0\n".encode() for i, line in enumerate(lines))
            reduced = p.reduce_probe(original, raw, info["wire"], info["proof"], result["arm"])
            if raw:
                self.assertEqual(reduced.pop("minor")["thread_inside_brackets"], 137)
                self.assertEqual(reduced.pop("major")["process_span"], 0)
            self.assertEqual(json.loads(json.dumps(reduced)), result["aead"])


if __name__ == "__main__":
    unittest.main()
