# SPDX-License-Identifier: GPL-3.0-or-later
"""PHY-01 offline transfer checks. No fit or network access."""

import json
from pathlib import Path

from phy01.transfer import PUBLIC
from sim07c.bridge import check as check

HERE = Path(__file__).resolve().parent
DATA = PUBLIC.parent / "transfer-v1"
E = PUBLIC.parents[1]
SOURCES = {
    "archive": "tcp-replay/v1/archive.json",
    **{
        name: f"phy01/v{v}/{name}.json"
        for v, files in enumerate(
            [
                "off01 off02 contrast prior transfer layout96",
                "smb closure",
                "igb clock scorecard",
            ],
            1,
        )
        for name in files.split()
    },
    "native": "eth06/retrospective-v1/native.json",
    "single": "eth06/turn83-v1/singles.json",
    "old": "eth06/physical-94-v1/igb.json",
    "gro": "sim07c/v1/gro.json",
    "windows": "sim07c/v1/windows.json",
}


def source(name):
    return json.loads((E / SOURCES[name]).read_bytes())


def canonical(x):
    return json.loads(json.dumps(x, allow_nan=False))
