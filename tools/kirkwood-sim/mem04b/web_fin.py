# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate follow-up on HTTP shutdown on the isolated 8139cp path."""
import json
from pathlib import Path
from unittest.mock import patch

from . import web

HERE = Path(__file__).resolve().parent


def plan():
    first = web.plan()
    rows = [dict(x, close="drain") for x in first]
    crossed = []
    for mode in web.MODES:
        for arm in "AB":
            base = next(x for x in first if x["method"] == mode and x["arm"] == arm)
            for flip in range(2):
                off = (base["pause_ms"] + flip) % 2
                crossed.append(dict(base, close=("on", "off")[off],
                                    pause_ms=base["pause_ms"] + 8*(1+off)))
    for i, block in enumerate((crossed, reversed(crossed))):
        rows.extend(dict(x, rotation=i+1) for x in block)
    return rows


def instrument():
    src = web.instrument()
    edits = [
        ("#include <poll.h>", """#include <poll.h>
#include <linux/ethtool.h>
#include <linux/sockios.h>

static unsigned feature(int fd,unsigned cmd,unsigned value) {
    struct ethtool_value arg={.cmd=cmd,.data=value};
    struct ifreq r={.ifr_name="eth0",.ifr_data=(void *)&arg};
    CHECK(!ioctl(fd,SIOCETHTOOL,&r));
    return arg.data;
}"""),
        ("    CHECK(side==client", """    unsigned mode=idx/8, tso=0, back=0, loops=0;
    idx%=8;
    CHECK(mode<3);
    CHECK(side==client"""),
        ("        old=ceiling(0);", """        CHECK(feature(fd,ETHTOOL_GTSO,0)==1);
        if(mode==2) feature(fd,ETHTOOL_STSO,0);
        tso=feature(fd,ETHTOOL_GTSO,0);
        CHECK(tso==(mode!=2));
        old=ceiling(0);"""),
        ("        CHECK(!shutdown(fd,SHUT_WR));", """        if(!mode){
            int queued;
            do {
                CHECK(!ioctl(fd,TIOCOUTQ,&queued) && queued>=0);
                if(queued) CHECK(!usleep(1000));
                loops++;
                CHECK(ns()-end<5000000000ULL);
            } while(queued);
        }
        CHECK(!shutdown(fd,SHUT_WR));"""),
        ("    CHECK(!close(fd));", """    if(!client){
        if(!tso) feature(fd,ETHTOOL_STSO,1);
        back=feature(fd,ETHTOOL_GTSO,0);
        CHECK(back==1);
    }
    CHECK(!close(fd));"""),
        ("    for(unsigned i=0;i<count;i++) printf(\" %llu\",(unsigned long long)marks[i]);\n    puts(\"\");\n}", """    for(unsigned i=0;i<count;i++) printf(" %llu",(unsigned long long)marks[i]);
    printf(" %u %u %u\\n",tso,back,loops);
}"""),
    ]
    for before, after in edits:
        web.check(src.count(before) == 1, before)
        src = src.replace(before, after)
    return src


def acquire(lab, work):
    rows, code = plan(), instrument()
    with patch.multiple(web, plan=lambda: rows, instrument=lambda: code,
                        EXTRA=web.EXTRA + ["tso", "back", "loops"]):
        web.acquire(lab, work)
    p = work / "sources.json"
    d = json.loads(p.read_bytes())
    d.update(followup=web.digest(Path(__file__)), fin_plan=web.digest(HERE / "web-fin-plan.md"))
    p.write_text(json.dumps(d, indent=2, sort_keys=True) + "\n")
