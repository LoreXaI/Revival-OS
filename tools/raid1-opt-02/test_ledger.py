import unittest
from ledger import classify
from reader import parse
from test_reader import wire


class Audit(unittest.TestCase):
    def test_missing_done(self):
        blob = wire("continuous").rsplit(b"DONE", 1)[0]
        r = parse(blob, "continuous")
        self.assertFalse(r["all_completed"])
        self.assertIsNone(r["elapsed_ns"])
        self.assertEqual(r["pread_ns"]["n"], 1024)
        self.assertEqual(r["delivered_B"], 4*1024*1024)
        with self.assertRaises(ValueError):
            parse(blob.splitlines(keepends=True)[0]+b"".join(blob.splitlines(keepends=True)[1:-1]),"continuous")

    def test_separate(self):
        record = dict(array_status="idle_clean", payload_status="untested",
                      metric_scope="diagnostic", telemetry="missing_post",
                      md_return="verified", formal_timing=False)
        axes = classify(record)
        for key, axis in [('array_status','integrity'), ('payload_status','integrity'),
                          ('metric_scope','measurements'), ('telemetry','telemetry'),
                          ('md_return','recovery'), ('listener','recovery')]:
            changed = classify(dict(record, **{key:"other"}))
            self.assertEqual([k for k in axes if axes[k]!=changed[k]], [axis])
