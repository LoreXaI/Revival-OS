# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect bounded private reuse against kernel sendfile under fixed competing work."""

from unittest.mock import patch

from . import lowat, transfer
from .transfer import HERE, check

FIELDS = ["finish", "progress", "background", "hitrate_ns"]


def plan():
    rows = transfer.plan()
    for r in rows:
        mode = (r["pause_ms"] + 3) % 4
        r.update(pause_ms=mode + 4 * int(bool(r["rate"])), rate=0)
    return rows


def instrument():
    src = transfer.instrument()
    for a, b in (
        (
            "unsigned mode=pause_ms;",
            """unsigned index=pause_ms%4, objects=4+pause_ms/4;
    unsigned mode=index==3?2:1, slots=index==1?4:(index==2?5:1);
    static unsigned char page[5][65536];
    int tag[5]={-1,-1,-1,-1,-1};""",
        ),
        ("for(unsigned i=0;i<count;i++) {", "for(unsigned i=0;i<objects;i++) {"),
        (
            "    uint64_t start=ns(),lag=0,first=0;",
            """    uint64_t *steps=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    CHECK(steps!=MAP_FAILED);
    uint64_t start=ns(),lag=0,first=0;
    if(tx){
        child=fork();
        CHECK(child>=0);
        if(!child){
            close(input);
            close(fd);
            volatile unsigned x=7;
            for(unsigned q=0;q<48;q++){
                for(unsigned j=0;j<500000;j++) x=x*1664525u+1013904223u;
                steps[q]=ns()-start;
            }
            _exit(0);
        }
    }""",
        ),
        (
            """        memcpy(expected,&i,sizeof i);
        if (tx && rate)""",
            """        unsigned obj=i%objects,slot=obj%slots;
        memcpy(expected,&obj,sizeof obj);
        if (tx && rate)""",
        ),
        ("off_t at=i*size+off;", "off_t at=obj*size+off;"),
        (
            """                        CHECK(pread(input,buf,left,at)==(ssize_t)left);
                        reads++;
                        k=send(fd,buf,left,MSG_NOSIGNAL);""",
            """                        if(tag[slot]!=(int)obj){
                            CHECK(!off && pread(input,page[slot],size,at)==(ssize_t)size);
                            tag[slot]=obj;
                            reads++;
                        }
                        k=send(fd,page[slot]+off,left,MSG_NOSIGNAL);""",
        ),
        (
            "    clock_row(cb);",
            """    if(child){
        int status=0;
        CHECK(waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==0);
        child=0;
    }
    unsigned progress=0;
    if(tx) for(unsigned j=0;j<48;j++){
        CHECK(steps[j]>0);
        progress+=steps[j]<=200000000;
    }
    uint64_t finish=ns()-start;
    clock_row(cb);""",
        ),
        (
            '    puts("");',
            """    printf(" %llu %u %llu %llu",(unsigned long long)finish,progress,(unsigned long long)steps[47],(unsigned long long)steps[0]);
    CHECK(!munmap(steps,4096));
    puts("");""",
        ),
    ):
        check(src.count(a) == 1, a)
        src = src.replace(a, b)
    return src


def acquire(lab, work):
    src = instrument()
    with patch.multiple(lowat, plan=plan, instrument=lambda: src, EXTRA=FIELDS):
        lowat.acquire(lab, work, plan_file=HERE / "REUSE.md")


def inspect(d):
    from .transport import summarize

    mode = d["case"]["pause_ms"]
    t = d["results"][0]
    arm = mode % 4
    check(t["reads"] == ((64, 4, 4, 0) if mode < 4 else (64, 28, 5, 0))[arm], "reads")
    check(
        t["finish"] >= max(t["drain"], t["background"])
        and t["background"] > t["hitrate_ns"] > 0
        and 0 <= t["progress"] <= 48,
        "competitor",
    )
    row = summarize("reuse", d)
    row.update(
        profile=str(4 + mode // 4),
        arm=("single", "four", "five", "sendfile")[arm],
        background_ms=t["background"] / 1e6,
        progress=t["progress"],
        finish_ms=t["finish"] / 1e6,
    )
    return row
