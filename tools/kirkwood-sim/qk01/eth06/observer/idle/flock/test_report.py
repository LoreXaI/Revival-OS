#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject changed or incomplete fixture results without any guest."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parent
data_dir=root.parents[6]/"wiki/docs/testing/evidence/eth06/fix-v1"
raw=(data_dir/"observations.json").read_bytes()
result=(data_dir/"flock.json").read_bytes()


def validate(path):
    return subprocess.run([sys.executable, "-B", root/"report.py", path], capture_output=True)


assert validate(data_dir/"observations.json").stdout==result
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"bad.json"
    for change in (
        lambda d:d["empty"].pop(),
        lambda d:d["rolling"][0][2]["calls"].pop(),
        lambda d:d["rolling"][0][2]["calls"][2].update(elapsed_ns=-1),
        lambda d:d["empty"][1][1]["calls"][0].update(mode=8),
        lambda d:d["contention"][0]["busy_C"].update(rc=0),
        lambda d:d["contention"][2]["busy_A"]["calls"][0].update(error=0),
        lambda d:d["rolling"][0][1].update(receipts=31),
        lambda d:d.update(fit_allowed=True),
    ):
        data=json.loads(raw)
        change(data)
        path.write_text(json.dumps(data))
        r=validate(path)
        assert r.returncode!=0 and b'AssertionError' in r.stderr
print("PASS: original plus eight mutations")
