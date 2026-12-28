# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed competing task in the send loop. Sender timers stay in the guest."""

from unittest.mock import patch

from . import boundary, budget, lowat, step, transfer
from .transfer import HERE, check

FIELDS = ["maxcall"] + [f"delay{i}" for i in range(24)]


def plan():
    return [
        dict(r, arm="bounded" if r["arm"] == "128" else r["arm"])
        for r in budget.plan()
        if r["size"] > 65536 and r["pause_ms"] in (0, 2, 4, 5, 6)
    ]


def instrument():
    src = step.instrument()
    for a, b in (
        (
            "unsigned requested=target/2;",
            """unsigned limit=arm==2?262144:size;
    if(arm==2) target=2097152;
    unsigned requested=target/2;""",
        ),
        (
            "    uint64_t marks[4]",
            """    uint64_t delay[24]={0},maxcall=0;
    unsigned done=0;
    uint64_t marks[4]""",
        ),
        (
            "    for(unsigned i=0;i<count;i++){",
            """    for(unsigned i=0;i<count;i++){""",
        ),
        (
            "    for(unsigned off=0;off<size;){",
            """    for(unsigned off=0;off<size;){
            if(tx) other(t,delay,&done);""",
        ),
        ("{expected+h,size-h}", "{expected+h,size-off>limit?limit-(h-off):size-h}"),
        (
            "                n=sendmsg",
            """                uint64_t before_call=ns();
                n=sendmsg""",
        ),
        (
            "                int error=errno;",
            """                int error=errno;
                uint64_t dt=ns()-before_call;
                if(dt>maxcall) maxcall=dt;""",
        ),
        (
            "CHECK(poll(&p,1,3000)==1 && (p.revents&POLLOUT));",
            """for(;;) {
                        other(t,delay,&done);
                        int timeout=3000;
                        if(done<24){
                            uint64_t now=ns(),due=t+(done+1)*10000000ULL;
                            if(due<=now) continue;
                            timeout=(due-now+999999)/1000000;
                        }
                        int nready=poll(&p,1,timeout);
                        CHECK(nready>=0 && (nready || done<24));
                        if(nready){CHECK(p.revents&POLLOUT);break;}
                    }""",
        ),
        (
            "                if((unsigned)n<size-off){",
            "                if((unsigned)n<(size-off>limit?limit:size-off)){",
        ),
        (
            "        int pending;",
            """        while(done<24){
            other(t,delay,&done);
            if(done<24){
                uint64_t due=t+(done+1)*10000000ULL;
                struct timespec date={due/1000000000,due%1000000000};
                CHECK(!clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&date,NULL));
            }
        }
        int pending;""",
        ),
        (
            '    puts("");',
            """    printf(" %llu",(unsigned long long)maxcall);
    for(unsigned j=0;j<24;j++) printf(" %llu",(unsigned long long)delay[j]);
    puts("");""",
        ),
        (
            "static void transfer(",
            """static void other(uint64_t t,uint64_t *delay,unsigned *done){
    while(*done<24){
        uint64_t due=t+(*done+1)*10000000ULL;
        uint64_t now=ns();
        if(now<due) return;
        delay[(*done)++]=now-due;
        volatile unsigned x=9;
        for(unsigned k=0;k<5000;k++) x=x*1664525u+1013904223u;
    }
}
static void transfer(""",
        ),
    ):
        check(src.count(a) == 1, a)
        src = src.replace(a, b)
    return src


def acquire(lab, work):
    from sim07c.guest import run

    src = instrument()
    with (
        patch.multiple(
            lowat, plan=plan, instrument=lambda: src, EXTRA=budget.FIELDS + FIELDS
        ),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", boundary.capture),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "LOOP.md")
