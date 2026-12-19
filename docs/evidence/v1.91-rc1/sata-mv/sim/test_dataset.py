"""Audit the recorded tables independently of the event loop."""
import csv
from pathlib import Path
import unittest

from compare import compare
from sensitivity import records

HERE = Path(__file__).resolve().parent


def read(name):
    with (HERE / name).open() as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


class Dataset(unittest.TestCase):
    def test_completeness(self):
        rows = read("results.tsv")
        self.assertEqual(len(rows), 240)
        self.assertEqual(sum(int(r["ios"]) for r in rows), 1334400)
        pairs = list(compare(rows))
        self.assertEqual(len(pairs), 192)
        self.assertEqual([{k: str(v) for k, v in r.items()} for r in pairs], read("comparisons.tsv"))
        for r in rows:
            self.assertLessEqual(int(r["handled"]), int(r["irq_actions"]))
            self.assertLessEqual(int(r["irq_actions"]), int(r["cpu_entries"]))
            self.assertEqual(int(r["admin_locks"]), int(r["edma_stops"]))
            if r["workload"] == "1x0":
                self.assertEqual(float(r["mmio_io"]), 8)
                self.assertEqual(int(r["notify_p99_us"]), int(r["usecs"])+int(r["propagation_us"]))

    def test_missing_duplicate_invalid(self):
        rows = read("results.tsv")[:5]
        for invalid in (rows[:-1], rows + rows[:1], rows[:-1]+[dict(rows[-1], failed="1")]):
            with self.assertRaises(ValueError):
                list(compare(invalid))

    def test_ack_alternatives(self):
        rows = list(records())
        self.assertEqual(len(rows), 960)
        self.assertEqual([{k: str(v) for k,v in r.items()} for r in rows], read("sensitivity.tsv"))
        self.assertEqual(sum(r["live_tags"] for r in rows), 32)
        for r in rows:
            self.assertEqual(r["issued"], r["retired"] + r["live_tags"])
            if r["keep_new_count"]:
                self.assertEqual(r["live_tags"], 0)


if __name__ == "__main__":
    unittest.main()
