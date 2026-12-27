#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mounted ext4 primary and optional media on synthetic paths only."""
import json
from pathlib import Path
import runpy
import sys
import tempfile

base = runpy.run_path(str(Path(__file__).with_name("test-storage-protection.py")))
UNAVAILABLE = "filesystem-unavailable"
PRIMARY_STOP = "11100"
OPEN = "00000"


def check(fixture, stamp, expected, reason):
    status, flags, _ = fixture.evaluate(stamp, [fixture.disk(stamp)])
    assert "".join(flags) == expected, (status, flags, expected)
    assert status["reason"] == reason, (status, reason)
    run = fixture.path/"run/revival-storage-protection"
    history = json.loads((run/"history").read_bytes())
    proof = (run/"gate-proof").read_text()
    assert history["gate_proof"] == proof
    assert "".join(proof.split()[4:9]) == expected


def once(path, command):
    fixture = base["Fixture"](path, command)
    fixture.write("sys/class/block/md72/md/degraded", "0\n")
    return fixture


def main(command):
    if not command or not __debug__:
        raise SystemExit("test-ext4-shutdown.py EVALUATOR_COMMAND ... (assertions required)")
    n = 0
    for target, expected in (("md17", PRIMARY_STOP), ("md72", "01000")):
        for forced, errors, flags, reason in [
                (None, "0\n", OPEN, None),
                ("0\n", "0\n", OPEN, None),
                ("0\n", "4294967295\n", OPEN, "ext4-errors"),
                ("1\n", "0\n", expected, UNAVAILABLE),
                ("1\n", None, expected, UNAVAILABLE),
                ("1\n", "12\n", expected, UNAVAILABLE),
                (None, "12\n", OPEN, "ext4-errors")]:
            with tempfile.TemporaryDirectory() as path:
                f = once(path, command)
                location = f.path/"sys/fs/ext4"/target
                if forced is not None:
                    (location/"forced_shutdown").write_text(forced)
                if errors is None:
                    (location/"errors_count").unlink()
                else:
                    (location/"errors_count").write_text(errors)
                check(f, 100, flags, reason)
                n += 1
    for name in ("forced_shutdown", "errors_count"):
        for bad in ["", "0", "00\n", "0\n0\n", "0\0\n", "+0\n", " \n", "-1\n", "4294967296\n",
                    "9999999999999999999999\n", "symlink", "directory", "2\n"]:
            with tempfile.TemporaryDirectory() as path:
                f = once(path, command)
                p = f.path/"sys/fs/ext4/md17"/name
                p.unlink(missing_ok=True)
                if bad == "symlink":
                    p.symlink_to("target")
                    p.with_name("target").write_text("0\n")
                elif bad == "directory":
                    p.mkdir()
                else:
                    p.write_text(bad)
                if name=="errors_count" and bad=="2\n":
                    check(f, 100, OPEN, "ext4-errors")
                else:
                    check(f, 100, PRIMARY_STOP, UNAVAILABLE)
                n += 1
    with tempfile.TemporaryDirectory() as path:
        f = once(path, command)
        (f.path/"sys/fs/ext4/md17/errors_count").unlink()
        check(f, 100, PRIMARY_STOP, UNAVAILABLE)
        n += 1
    for native in (True, False):
        with tempfile.TemporaryDirectory() as path:
            f = once(path, command)
            loc = f.path/"sys/fs/ext4/md17"
            count, state = loc/"errors_count", loc/"forced_shutdown"
            if native:
                state.write_text("0\n")
            check(f, 100, OPEN, None)
            count.write_text("1\n")
            check(f, 101, OPEN, "ext4-errors")
            if not native:
                check(f, 102, OPEN, "ext4-errors")
                n += 1
                continue
            state.write_text("1\n")
            check(f, 102, PRIMARY_STOP, UNAVAILABLE)
            check(f, 140, PRIMARY_STOP, UNAVAILABLE)
            state.write_text("0\n")
            reason = "ext4-errors"
            check(f, 141, "10000", reason)
            check(f, 170, "10000", reason)
            check(f, 171, OPEN, reason)
            n += 1
    print("PASS", n, "ext4 synthetic cases, forced shutdown, historical errors, fallback, malformed data, media, proof, hysteresis")


if __name__ == "__main__":
    main(sys.argv[1:])
