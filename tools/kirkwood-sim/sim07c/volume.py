# SPDX-License-Identifier: GPL-3.0-or-later
"""Full dose and frame lengths only. No Samba, artificial discard maps."""

import asyncio
import json
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from sim07b.retrans import PUBLIC

from . import delivery, joint
from .delivery import HERE, digest

MSS = 1448
SIZES = json.loads((PUBLIC / "witness.json").read_bytes())["frames"][
    "eth06-f6-92-d-b2"
]["sizes"]
INDEX = [i for i, n in enumerate(SIZES) if n == 1048712][41]
START = sum(SIZES[:INDEX])
LO = START + 164 * MSS
END = START + 1048712
TOTAL = sum(SIZES)


def instrument():
    code = joint.instrument()
    code = code.replace("810880", "1048712")
    code = code.replace(
        "    unsigned release=size*writes;",
        """    const unsigned sizes[]={"""
        + ",".join(map(str, SIZES))
        + """};
    CHECK(count==1 && size==51389717);
    count=69;
    size=1048712;
    unsigned release=size*writes;""",
    ).replace("count==6 && writes", "count==69 && writes")
    code = code.replace(
        "        memcpy(expected,&i,sizeof i);",
        """        release=size=sizes[i];
        memcpy(expected,&i,sizeof i);""",
    )
    first = code.index("                if (tx && i==5)")
    end = code.index("                ssize_t k=tx?", first)
    code = (
        code[:first]
        + """                if (tx) {
                    if (off==0 || (i=="""
        + str(INDEX)
        + """ && left==360)) {
                        int pending;
                        do {
                            CHECK(!ioctl(fd,TIOCOUTQ,&pending));
                            if (pending) usleep(1000);
                            CHECK(ns()-start<50000000000ULL);
                        } while (pending);
                    }
                    if (i=="""
        + str(INDEX)
        + """ && left>360) left-=360;
                }
"""
        + code[end:]
    )
    code = code.replace(
        "if (!tx && (!off || (size_t)k==left))",
        "if (i<12 && !tx && (!off || (size_t)k==left))",
    )
    return code


def mask(name):
    if name == "start":
        return set()
    return {LO + (i - 4 * 560) * MSS for i in joint.drops(name) if i < 5 * 560}


def plan():
    return [
        {
            "size": TOTAL,
            "writes": 1,
            "rate": 0,
            "wire_mbps": 100,
            "count": 1,
            "source": 0,
            "mode": "native",
            "scenario": kind,
            "pause_ms": 0,
        }
        for kind in ("start", "one", "regular", "irregular")
    ]


def acquire(lab, work):
    from . import guest

    with patch.object(delivery, "instrument", return_value=instrument()):
        delivery.build(lab, work)
    path = work / "sources.json"
    sources = json.loads(path.read_bytes())
    sources["plan"] = digest(HERE / "JOINT.md")
    path.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")

    class Bridge(guest.Bridge):
        def __init__(self, case):
            super().__init__(case)
            self.reject = mask(case["scenario"])
            self.again = max(self.reject, default=-1)
            self.reached = True

        def schedule(self, now, side, frame, queue):
            action = super().schedule(now, side, frame, queue)
            if action and action[1]:
                _, r = action
                if r["B"] and r["edge"] in self.reject:
                    if r["edge"] == self.again:
                        self.again = -1
                    else:
                        self.reject.remove(r["edge"])
                    self.drop += 1
                    return None
            return action

    run = guest.run
    with (
        (work / "guest.jsonl").open("x") as out,
        (work / "guest.log").open("x") as log,
        redirect_stdout(out),
        redirect_stderr(log),
        patch.multiple(
            run,
            Conditioner=Bridge,
            relay=guest.relay,
            forward=guest.forward,
            FIELDS=run.FIELDS + delivery.EXTRA + joint.EXTRA,
        ),
    ):
        asyncio.run(run.run(lab, work / "disk", plan()))
