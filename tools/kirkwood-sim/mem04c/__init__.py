# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04C. Public replay is read-only. Acquisition is a separate entry point."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
E = HERE.parents[2] / "wiki/docs/testing/evidence"
DATA = E / "mem04c/v1"
PHY = E / "phy01/resume-v1"


def check(ok, reason="inconsistent evidence"):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def dump(data):
    return (
        json.dumps(data, sort_keys=True, indent=2, allow_nan=False, ensure_ascii=False)
        + "\n"
    )
