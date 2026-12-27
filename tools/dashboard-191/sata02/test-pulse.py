# SPDX-License-Identifier: GPL-3.0-or-later
"""Only run the memory-backed translation unit, never the lab binary."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

base = Path(__file__).resolve().parent
key = "a"*64
with tempfile.TemporaryDirectory() as tmp:
    fake = Path(tmp)/"synthetic"
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-O2",
                    base/"test-pulse.c", "-o", fake], check=True)
    symbols = subprocess.check_output(["nm", "-u", fake], text=True)
    for symbol in ("open", "open64", "pread", "pread64", "ioctl", "realpath", "read"):
        assert " "+symbol+"@" not in symbols

    def case(index, fault, reads):
        port = "1" if index == 1 else "2"
        deadline = "9999" if fault == "expired" else "10100"
        data = f"B ACTIVE-IO {index} {key} {deadline}\n"
        run = subprocess.run([fake, "sdb3", "1", "33", "ata3", port, key,
                              str(index), "boot", deadline], text=True,
                             input="" if fault == "denied" else data,
                             env=dict(os.environ, FAULT=fault, PORT=port, PULSE=str(index)),
                             capture_output=True, timeout=2)
        assert run.stderr.count("READ\n") == reads, (fault, run)
        if fault:
            assert run.returncode == 2 and not run.stdout, run
        else:
            assert run.returncode == 0 and json.loads(run.stdout) == {
                "direct_ro": True, "reads_cs": list(range(10000, 10080, 10))}, run

    for i in range(1, 4):
        case(i, "", 8)
    for error in ("wwid", "stale", "sleep", "suspended", "role", "degraded", "pci",
                  "expired", "denied", "maintenance", "busy"):
        case(1, error, 0)
    for error, count in (("slow", 1), ("short", 1), ("resync", 2), ("swap", 3)):
        case(1, error, count)
    print("PASS synthetic only: 3 pulses, 11 refusals, 4 interrupted pulses")
