import unittest
from rpc import clocks, align


class Rpc(unittest.TestCase):
    def setUp(self):
        self.trace = dict(schema="raid1-opt-02-census-rpc-v1", before_ns=100, after_ns=112,
            spawn_begin_ns=101, spawn_end_ns=102, stdin_complete_ns=103, first_stdout_ns=106,
            stdout_eof_ns=107, stderr_eof_ns=104, wait_begin_ns=108, wait_end_ns=109,
            process_end_ns=110, ssh_rc=0, status="ok", error=None, budget_ns=10, deadline_ns=110,
            stderr_bytes=0, side="before", line_completions=[
                dict(kind=k,pc_ns=106,bytes=25) for k in ("edge","map1","map2","complete")])

    def test_coalesced_lines(self):
        data = clocks(self.trace,130,dict(irq=[(99,103,10),(102,111,12),(110,119,13)]))
        self.assertEqual(data["watch_inside"]["irq"],1)
        self.assertEqual({line[1] for line in data["lines"]},{6})
        self.assertEqual(data["from_origin_ns"],-30)

    def test_timeout(self):
        self.trace.update(status="interrupted",error="timeout", wait_end_ns=None, ssh_rc=None,
                          wait_begin_ns=None,stdout_eof_ns=None,line_completions=[])
        self.assertIsNone(clocks(self.trace,130,{})["elapsed_ns"]["wait_end"])

    def test_late_exit(self):
        self.trace.update(wait_end_ns=111)
        with self.assertRaises(ValueError):
            clocks(self.trace,130,{})

    def test_missing_offset(self):
        self.assertIsNone(align(dict(a=[(0,1,1),(2,3,7)]),0,""))

    def test_progress(self):
        out = align(dict(a=[(20,27,1),(10,22,1)]), 10,
                    "progress-clock 0.01 1024 40960\nprogress-clock 1.01 2048 40960")
        self.assertEqual(out["samples"][1]["interval_MiB_s"],1)
        self.assertEqual(out["samples"][0]["stamp_from_origin_ns"],[-9999990,10000012])

    def test_marker_clocks_separate(self):
        self.trace.update(remote_marks=[dict(phase=s,pc_ns=106,uptime_cs=200+i)
                                       for i,s in enumerate(("loader","body","smb-begin","smb-end"))],
                          first_payload_ns=106)
        last = clocks(self.trace,130,{})["marks"][-1]
        self.assertEqual(last["arrival_ns"],6)
        self.assertEqual(last["nas_from_first_cs"],3)
        self.trace["remote_marks"][2]["uptime_cs"] = 110
        with self.assertRaises(ValueError):
            clocks(self.trace,130,{})
