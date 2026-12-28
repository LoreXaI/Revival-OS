# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent equality boundary and a control without per-attempt socket inspections."""

from unittest.mock import patch

from . import budget
from .transfer import check


def plan():
    rows = budget.plan()
    small = [rows[0]]
    for r in (1, 2):
        for i, q in enumerate([48640, 46704, 47184]):
            for j in [1, 2, 3] if r == 1 else [3, 2, 1]:
                small.append(
                    dict(
                        rows[3 * i],
                        pause_ms=(2 + i) * 9 + j,
                        rotation=r,
                        arm=str(q + 2 * (j - 2)),
                    )
                )
    return small + [
        d
        for d in rows
        if d["size"] > 65536 and d["arm"] in ("auto", "1024", "2048", "start2048")
    ]


def instrument():
    src = budget.instrument()
    for a, b in (
        (
            "unsigned requested=target/2;",
            """if (profile>=2 && arm){
        unsigned goals[]={48640,46704,47184};
        target=goals[profile-2]+2*arm-4;
    }
    unsigned requested=target/2;""",
        ),
        (
            "struct sample x=read_state(fd);",
            "struct sample x={0}; if(profile>=2) x=read_state(fd);",
        ),
        (
            "                    x=read_state(fd);",
            "                    if(profile>=2) x=read_state(fd);",
        ),
    ):
        check(src.count(a) == 1, "anchor")
        src = src.replace(a, b)
    return src


def acquire(lab, work):
    from sim07c.guest import run

    from . import boundary, lowat, transfer

    src = instrument()
    with (
        patch.multiple(lowat, plan=plan, instrument=lambda: src, EXTRA=budget.FIELDS),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", boundary.capture),
    ):
        lowat.acquire(lab, work, plan_file=transfer.HERE / "STEP.md")
