# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic local pipes. No transport. Run beside adapter.py on Linux."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import select
import subprocess as sp
import time
import unittest

import adapter as a


KEY = "a"*64


def fixture(role):
    fields = " passed,good,3 passed,good,4" if role == "health" else ""
    irq = "-" if role == "health" else "191"
    # Same framing, real process identity and clock. Force payload > PIPE_BUF.
    return a.PREFIX + a.VALIDATE + "    #" + "p"*9000 + """
    read -r up rest </proc/uptime
    printf '%s %s obs=%s,%s,0,0,0\\n' "$seq" '""" + KEY + fields + """' "$up" """ + irq + """
done
"""


@contextmanager
def paused(role):
    cmd, payload = a.bootstrap(a.HEADER, fixture(role))
    started_ns = time.monotonic_ns()
    deadline = started_ns/1e9 + 2
    p = sp.Popen(["/bin/sh", "-c", cmd], stdin=sp.PIPE, stdout=sp.PIPE,
                 stderr=sp.PIPE, bufsize=0)
    try:
        # A nonblocking write of the entire payload need not complete.
        os.set_blocking(p.stdin.fileno(), False)
        left = memoryview(payload)
        while left:
            timeout = max(0, deadline - time.monotonic())
            if not select.select([], [p.stdin], [], timeout)[1]:
                raise TimeoutError("bootstrap")
            written = os.write(p.stdin.fileno(), left)
            if not written:
                raise BrokenPipeError("bootstrap")
            left = left[written:]
        # Confirm exec of the exact script before the intentional idle gap.
        cmdline = Path(f"/proc/{p.pid}/cmdline")
        while payload not in cmdline.read_bytes().split(b"\0"):
            if p.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("no exec")
            time.sleep(.005)
        if select.select([p.stdout, p.stderr], [], [], .20)[0] or p.poll() is not None:
            raise RuntimeError("output before request")
        yield p, started_ns
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=2)
        for fd in (p.stdin, p.stdout, p.stderr):
            fd.close()


class Adapter(unittest.TestCase):
    def test_pins(self):
        for text, sha in (
                (a.HEADER, "f2c29143c42ee6468bc0758adc6ac8880b1eb2a717a0229a74a5accde2329b55"),
                (a.BOOT, "e03eff57f6665487c4e03c8dc3cdc9f7b48484a8c9b8a07a85c9cf7e995a9dd9")):
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), sha)

    def test_reject_drift(self):
        body = fixture("health")
        for h, b in ((a.HEADER + " ", body), (a.HEADER, " " + body),
                     (a.HEADER, body.replace(a.VALIDATE, "")), (a.HEADER, body + "guard_next\n")):
            with self.assertRaises(ValueError):
                a.bootstrap(h, b)

    def test_paused(self):
        for role in ("health","irq"):
            with self.subTest(role=role), paused(role) as (p, _):
                out, err = p.communicate(b"1\n2\n", timeout=2)
                self.assertEqual((err, p.returncode), (b"", 0))
                first, second = out.splitlines()
                self.assertRegex(first, rb"^a=%d,[1-9][0-9]* 1 " % p.pid)
                self.assertTrue(second.startswith(b"2 "))
                self.assertEqual(out.count(b"a="), 1)

    def test_bad_marker_or_payload(self):
        cmd, payload = a.bootstrap(a.HEADER, fixture("irq"))
        for raw in (payload+b"0\n", payload+b"2\n", payload+b"?\n", payload[:-1],
                    payload.replace(b"ppp", b"qqq", 1)):
            p = sp.run(["/bin/sh", "-c", cmd], input=raw, timeout=2, capture_output=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertEqual(p.stdout, b"")

    def test_no_second_anchor(self):
        cmd,payload = a.bootstrap(a.HEADER,fixture("irq"))
        for repeated in (b"1\n",b"3\n"):
            p = sp.run(["/bin/sh", "-c", cmd], input=payload+b"1\n"+repeated,
                       timeout=2, capture_output=True)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(p.stdout.count(b"a="), 1)
            self.assertEqual(p.stdout.count(b"\n"), 1)


if __name__ == "__main__":
    unittest.main()
