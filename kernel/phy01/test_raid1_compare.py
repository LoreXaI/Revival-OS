# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject ambiguous S7 spans even when adjacent S5.4 events look plausible."""
from pathlib import Path
import tempfile
import unittest

from raid1_compare import budget, checked, worker


def switch(t,p,q):
    return t,p,"sched_switch",dict(prev=p,next=q)


def done(t,p=2,ok=1):
    return t,p,"md_done_sync",dict(sectors=128,ok=ok)


class CheckComparison(unittest.TestCase):
    def test_slices(self):
        rows = [switch(11,1,2),done(13),done(14),switch(20,2,1),
                switch(25,1,2),switch(28,2,3)]
        data = worker(rows)
        self.assertEqual(data["scheduled_ns"],12)
        self.assertEqual(data["scheduled_ns_in_slices_with_completions"],9)
        self.assertIsNone(data["comparison_ns"])
        self.assertEqual(data["slices_by_completions"],{"0":1,"2":1})

    def test_incomplete(self):
        begin, end = switch(0,1,2), switch(10,2,1)
        for rows in ([done(2),end], [begin,done(2)], [begin,done(2,ok=0),end],
                     [begin,done(2),done(4,3),end], [begin,done(2),switch(4,3,1),end]):
            with self.assertRaises(ValueError):
                worker(rows)

    def test_dose(self):
        costs = budget(dict(progress_KiB=1024,span_s=1),dict(slots_per_call=32778))
        self.assertEqual(costs["per_page_two_events_B_s"],32768)
        self.assertEqual(costs["per_block_one_event_B_s"],1024)
        self.assertEqual(costs["load_bytes_s"],2097152)
        with self.assertRaises(ValueError):
            budget(dict(progress_KiB=0,span_s=1),{})

    def test_unknown_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test"
            path.write_bytes(b"other")
            with self.assertRaises(ValueError):
                checked(path,"0"*64)
