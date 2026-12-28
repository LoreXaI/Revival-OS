# SPDX-License-Identifier: GPL-3.0-or-later
"""Move only the second shared-file pass. Preserve the primary experiment."""

import json
import os
import sys
from hashlib import sha256
from pathlib import Path

import acquire as base

PLAN = "f4da6b46c5fd1f8a257c5bb4ca69d885afe63873aef0f983f138fb1264279230"


def contrast(lab, work):
    os.umask(0o077)
    src = base.HERE / "storage.c"
    md = (base.HERE / "STORAGE.md").read_bytes().split(b"\n## Confronto finale")[0]
    primary = json.loads((work / "plan.json").read_bytes())
    base.g.require(
        primary["inputs"]["source"] == base.g.sha(src)
        and sha256(md).hexdigest() == PLAN,
        "contrast plan",
    )
    fixture = work / "shift"
    fixture.mkdir(mode=0o700)
    original = src.read_text()
    first = "        phase(i,'N',0,0,24,0);\n"
    scan = '        phase(i,"NSRDDRSN"[i],1,0,128,0);\n'
    base.g.require(original.count(first + scan) == 1, "phase order")
    (fixture / "storage.c").write_text(original.replace(first + scan, scan + first))
    (fixture / "STORAGE.md").write_bytes(md)
    base.g.write(
        fixture / "contrast.json",
        {
            "freeze": PLAN,
            "contrast": base.g.sha(Path(__file__)),
            "initial": base.g.sha(work / "plan.json"),
            "source": base.g.sha(fixture / "storage.c"),
        },
    )
    base.HERE = fixture
    base.acquire(lab, work / "later")


if __name__ == "__main__":
    contrast(*[Path(s).resolve() for s in sys.argv[1:]])
