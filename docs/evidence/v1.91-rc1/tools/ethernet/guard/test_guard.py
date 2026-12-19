#!/usr/bin/env python3
"""Offline replay of bounded Ethernet observations and isolated child processes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import ethernet_guard as g


BASE = g.Sample(1000, 100, 99000, 0, 0)


class Samples(unittest.TestCase):
    def test_limit_exact(self):
        for elapsed, delta, fail in ((100, 5500, False), (100, 5501, True),
                                     (101, 5555, False), (101, 5556, True)):
            row = g.Sample(1000+elapsed, 100+delta, 7, 0, 0).compare(BASE, BASE)
            self.assertEqual(row.get("failure"), "irq-rate-limit" if fail else None)
            self.assertTrue(row["count_decreased"])
            self.assertAlmostEqual(row["irq_per_s"], 100*delta/elapsed)

    def test_spurious_states(self):
        one = g.Sample(1200, 200, 8, 1, 4294779996)
        for before, after, label in [
            (BASE, one, "one-observed"),
            (one, g.Sample(1300, 250, 0, 0, one.last_ms), "cleared"),
            (g.Sample(1200, 200, 8, 12, 31), g.Sample(1300, 201, 9, 1, 50), "decreased"),
            (one, g.Sample(1300, 201, 9, 1, 10), "unchanged"),
        ]:
            row = after.compare(before, before)
            self.assertEqual(row["unhandled_state"], label)
            self.assertIn("failure", row)
            self.assertNotIn("unhandled_delta", row)
        self.assertNotIn("failure", g.Sample(1300, 201, 9, 1, one.last_ms).compare(one, one))

    def test_multiple_anomalies_kept(self):
        row = g.Sample(1100, 9000, 75, 4, 10).compare(BASE, BASE)
        self.assertEqual(set(row["reasons"]),
                         {"irq-rate-limit", "unhandled-increased", "last-unhandled-changed"})
        self.assertEqual(row["irq"], 9000)
        self.assertEqual(row["irq_per_s"], 8900)

    def test_counter_and_time_regression(self):
        row = g.Sample(1000, 10, 9, 0, 0).compare(BASE, BASE)
        self.assertEqual(row["reasons"], ["nonadvancing-uptime", "irq-counter-regression"])
        self.assertNotIn("irq_per_s", row)

    def test_initial_comparison(self):
        health = g.Sample(999, None, 2, 0, 0).compare(None, BASE)
        self.assertEqual(health["reasons"], ["uptime-regression"])
        self.assertNotIn("failure", g.Sample(1000, None, 0, 0, 0).compare(None, BASE))
        irq = g.Sample(1000, 99, 2, 0, 0).compare(None, BASE)
        self.assertEqual(irq["reasons"], ["irq-counter-regression"])
        self.assertNotIn("irq_per_s", irq)

    def test_replay_b(self):
        # Only uptime, vector and unhandled are available from the idle run.
        # The synthetic zeros isolate those three fields, not missing evidence.
        observations = [g.Sample(cs, irq, 0, value, 0) for cs, irq, value in
                        [(890, 7752, 5362), (991, 8747, 164), (1093, 9895, 331)]]
        first, second, third = observations
        self.assertEqual(second.compare(first, first)["failure"], "unhandled-decreased")
        # A separate pairwise replay. A live guard would already have stopped.
        self.assertEqual(third.compare(second, second)["failure"], "unhandled-increased")

    def test_protocol(self):
        for invalid in (b"3 key obs=12.01,12,1,1,3", b"2 key obs=12,23,1,2,3",
                        b"2 key obs=13.01,-,2,3,4", b"2 key obs=12.02,12,1,2,-1",
                        b"2 key obs=13.00,9,0,0,1 x", b"2 fail=untrusted,1", b"\xff"):
            with self.assertRaises(ValueError):
                g.decode(invalid, "irq", 2, "key", BASE, BASE)
        _, row = g.decode(b"1 key passed,good,3 unknown,unknown,- obs=12.00,-,9,0,0",
                          "health", 1, "key", BASE, None)
        self.assertEqual(row["smart"][0]["age_s"], 3)
        self.assertIsNone(row["irq"])
        _, row = g.decode(b"1 changed obs=12.00,120,7,0,0", "irq", 1, "key", BASE, None)
        self.assertEqual(row["failure"], "identity-mismatch")


def stop(p):
    p.kill()
    p.wait(timeout=2)


class Streams(unittest.TestCase):
    def observe(self, script, reason=None, channel="irq"):
        cancel = threading.Event()
        events = []
        argv = [sys.executable, "-u", "-c", script]
        with patch.dict(g.TIMINGS, {channel: (.02, .5, 1.5)}):
            def run():
                with g.watching(argv, channel, "key", BASE, cancel,
                                lambda rows, rc: events.extend(rows), stop):
                    if reason:
                        self.assertTrue(cancel.wait(1.5))
            if reason:
                with self.assertRaises(RuntimeError):
                    run()
                self.assertIn(reason, [r.get("failure") for r in events])
                self.assertTrue(cancel.is_set())
            else:
                run()
                self.assertFalse(cancel.is_set())
        return events

    def test_replay(self):
        script = """import sys
for line in sys.stdin:
    n=int(line)
    print(n, "key", f"obs={10+n}.00,{100+n*100},2,0,0")
"""
        rows = self.observe(script)
        self.assertGreaterEqual(len(rows), 2)
        self.assertEqual(rows[1]["irq_delta"], 100)
        self.assertEqual(rows[1]["nas_uptime_cs"], 1200)
        self.assertLessEqual(rows[0]["host_send_s"], rows[0]["client_s"])
        self.assertLessEqual(rows[0]["client_s"], rows[1]["host_send_s"])
        burst = self.observe(script.replace("n*100", "n*6000"), "irq-rate-limit")
        self.assertEqual(burst[1]["irq"], 12100)

    def test_health_failure_before_eof(self):
        rows = self.observe("print(input(), 'fail=storage,1'); raise SystemExit(1)",
                            "remote-storage", "health")
        self.assertEqual(rows[0]["remote_rc"], 1)
        self.assertNotIn("ssh-eof", [row.get("failure") for row in rows])

    def test_expiry(self):
        self.observe("import time; input(); time.sleep(.65)", "heartbeat-expired")

    def test_ssh_error_and_unexplained_eof(self):
        self.observe("input(); raise SystemExit(255)", "ssh-error")
        self.observe("input()", "ssh-eof")

    def test_broken_frames(self):
        for reply in ("print('wrong')", "print('x'*257)", "print('x',end='')",
                      "print('1 key obs=12.00,200,7,0,0\\n2 key obs=13.00,300,9,0,0')"):
            self.observe("input(); "+reply, "malformed-heartbeat")

    def test_local_shell(self):
        shells = [["sh"]]
        if shutil.which("busybox"):
            shells.append(["busybox", "sh"])
        with tempfile.TemporaryDirectory() as work:
            proc = Path(work)
            (proc/"irq/30").mkdir(parents=True)
            (proc/"uptime").write_text("12.34 11.22\n")
            (proc/"interrupts").write_text("  CPU0\n 30: 411 controller eth0\n")
            (proc/"irq/30/spurious").write_text("count 2\nunhandled 1\nlast_unhandled 33 ms\n")
            for shell in shells:
                body = g.proc_sample(30).replace("/proc/", work+"/")
                code = g.heartbeat(body+'echo "$seq key obs=$obs"')
                self.assertEqual(subprocess.check_output([*shell, "-c", code], input="1\n", text=True),
                                 "1 key obs=12.34,411,2,1,33\n")
                for stage in g.STAGES:
                    code = g.heartbeat(f"stage={stage}\nfalse\necho invalid-success")
                    r = subprocess.run([*shell, "-c", code], input="1\n2\n",
                                       capture_output=True, text=True)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertEqual(r.stdout, f"1 fail={stage},1\n")


if __name__ == "__main__":
    unittest.main()
