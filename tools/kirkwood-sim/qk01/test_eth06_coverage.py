"""Keep the public questions and operational ETH-06 identifiers aligned."""
import re
import unittest
from pathlib import Path


class Coverage(unittest.TestCase):
    def test_eth06_coverage(self):
        page = Path(__file__).resolve().parents[3] / "wiki/docs/testing/eth06-coverage.md"
        text = page.read_text(encoding="utf-8")
        questions = text.split("## Domande da chiudere\n")[1].split("## F0 ")[0]
        rows = [line for line in questions.splitlines() if line.startswith("| ")][1:]
        self.assertEqual(len(rows), 7)
        for row in rows:
            cells = row.split("|")[1:-1]
            self.assertEqual(len(cells), 3)
            self.assertTrue(all(c.strip() for c in cells))
        for phase, count in enumerate((2, 4, 6, 14, 3, 3, 3)):
            heading = f"## F{phase} "
            self.assertEqual(text.count(heading), 1)
            block = text.split(heading)[1].split("\n## ")[0]
            expected = []
            if phase == 2:
                expected.append("F2.SEG")
            for n in range(1, count + 1):
                suffixes = ("a", "b") if phase == 3 and n in (2, 8) else ("",)
                expected.extend(f"F{phase}.{n}{s}" for s in suffixes)
            ids = []
            for line in block.splitlines():
                if re.match(r"^\| F\d\.", line):
                    cells = [c.strip() for c in line.split("|")[1:-1]]
                    self.assertEqual(len(cells), 4, line)
                    self.assertTrue(all(cells), line)
                    ids.append(cells[0])
            self.assertEqual(ids, expected)
