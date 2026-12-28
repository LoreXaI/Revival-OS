# SPDX-License-Identifier: GPL-3.0-or-later
"""Match a native sender-side socket option against a fixed receiver."""

import asyncio
import json
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from . import transfer
from .transfer import HERE, QK, check, digest

LIMITS = (0, 16384, 65536, 262144)
EXTRA = ["lowat", *[f"out{i}" for i in range(64)], *[f"nsd{i}" for i in range(64)]]


def plan():
    rows = []
    for row in transfer.plan():
        mode = row["pause_ms"]
        row.update(pause_ms=(mode + 3) % 4 + 4 * int(bool(row["rate"])), rate=0)
        rows.append(row)
    return rows


def instrument():
    src = transfer.instrument()
    for a, b in (
        ("#include <sys/mman.h>", "#include <sys/mman.h>\n#include <linux/sockios.h>"),
        (
            "unsigned mode=pause_ms;",
            """unsigned mode=1, idx=pause_ms;
        unsigned limits[]={0,16384,65536,262144}, setting=limits[idx%4];
        int out[64]={0},nsd[64]={0};""",
        ),
        (
            "    unsigned mss=u.info.tcpi_snd_mss;",
            """    unsigned mss=u.info.tcpi_snd_mss;
    if (tx) {
        if (setting) CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_NOTSENT_LOWAT,&setting,sizeof setting));
        unsigned actual;
        socklen_t sl=sizeof actual;
        CHECK(!getsockopt(fd,IPPROTO_TCP,TCP_NOTSENT_LOWAT,&actual,&sl) && actual==setting);
    }""",
        ),
        (
            "        marks[i]=ns()-start;",
            """        if (tx) {
            CHECK(!ioctl(fd,TIOCOUTQ,out+i));
            CHECK(!ioctl(fd,SIOCOUTQNSD,nsd+i));
        }
        marks[i]=ns()-start;
        if(!tx && idx>=4 && i%8==7 && i<63) CHECK(!usleep(35000));""",
        ),
        (
            '    puts("");',
            """    printf(" %u",setting);
    for(unsigned i=0;i<64;i++) printf(" %d",out[i]);
    for(unsigned i=0;i<64;i++) printf(" %d",nsd[i]);
    puts("");""",
        ),
    ):
        check(src.count(a) == 1, "init")
        src = src.replace(a, b)
    return src


def acquire(lab, work, plan_file=HERE / "CREDIT.md"):
    from sim07c import delivery, guest

    with patch.object(delivery, "instrument", return_value=instrument()):
        delivery.build(lab, work)
    path = work / "sources.json"
    src = json.loads(path.read_bytes())
    src.update(plan=digest(plan_file), link=digest(QK / "eth06/qk_tcp/link.py"))
    path.write_text(json.dumps(src, sort_keys=True, indent=2) + "\n")
    with (
        (work / "guest.jsonl").open("x") as out,
        (work / "guest.log").open("x") as log,
        redirect_stdout(out),
        redirect_stderr(log),
        patch.object(guest.run, "FIELDS", guest.run.FIELDS + transfer.EXTRA + EXTRA),
    ):
        asyncio.run(guest.run.run(lab, work / "disk", plan()))
