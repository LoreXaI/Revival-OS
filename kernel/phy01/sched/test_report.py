"""Small synthetic S7 timeline plus negative controls on private guest captures."""
from pathlib import Path
import os
import struct
import unittest

import report
from report import reduce


class Timeline(unittest.TestCase):
    def test_queue(self):
        rows = [(0, 3, "md_speed", {}), (5, 3, "sched_switch", dict(prev=3, next=9, state=2)),
                (15, 9, "sched_wake", dict(task=3)), (16, 9, "sched_switch", dict(prev=9, next=3)),
                (20, 3, "sched_switch", dict(prev=3, next=9, state=0)),
                (25, 9, "sched_switch", dict(prev=9, next=3)), (27, 3, "md_wait_enter", {})]
        self.assertEqual(report.timelines(rows, False),
                         dict(pairs=2, blocked_ns=10, ready_ns=6, on_cpu_span_ns=11, wakes_while_current=0))
        rows.insert(1, (4, 3, "sched_wake", dict(task=3)))
        self.assertEqual(report.timelines(rows, False)["wakes_while_current"], 1)
        rows.pop(1)
        with self.assertRaisesRegex(ValueError, "unpaired"):
            report.timelines(rows[:2] + rows[3:], False)


@unittest.skipUnless(os.getenv("SCHED_RAW"), "requires private guest archive")
class Replay(unittest.TestCase):
    def test_scope(self):
        path = Path(os.environ["SCHED_RAW"])
        raw = (path/"plus/check.bin").read_bytes()
        pin = report.digest(path/"plus.img")
        report.trace(raw, True, pin)
        self.assertNotIn("5.12", reduce.SCHEMA)
        with self.assertRaisesRegex(ValueError, "image digest"):
            report.trace(raw, True, report.DIAG_PIN)
        with self.assertRaisesRegex(ValueError, "unknown event"):
            reduce.decode(raw, 80, 0)
        offset = next(i for i in range(64, len(raw), 64) if
                      struct.unpack_from("<HH", raw, i+12) == (5, 12))
        altered = bytearray(raw)
        struct.pack_into("<I", altered, offset+28, 4)
        with self.assertRaisesRegex(ValueError, "pair"):
            report.trace(altered, True, pin)
        with self.assertRaisesRegex(ValueError, "length"):
            report.trace(raw[:-64], True, pin)
