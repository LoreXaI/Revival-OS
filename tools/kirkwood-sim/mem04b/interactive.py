# SPDX-License-Identifier: GPL-3.0-or-later
"""Second independent service on the same pair of ARM guests."""

from unittest.mock import patch

from mem04 import budget, lowat, step, transfer
from mem04.transfer import check

from .copy import plan
from .gate import HERE


def source():
    src = step.instrument()
    for a, b in (
        (
            "static void transfer(",
            (HERE / "interactive.inc").read_text() + "\nstatic void transfer(",
        ),
        (
            "    if(!tx){\n        struct sockaddr_in local",
            """    int http=-1;
    if(!tx){
        http=extra(tx,port);
        struct sockaddr_in local""",
        ),
        (
            "    struct sample begin=",
            """    if(tx) http=extra(tx,port);
    else {
        int srv=http;
        http=accept(srv,NULL,NULL);
        CHECK(http>=0 && !close(srv));
    }
    struct timing *r=mmap(NULL,sizeof *r,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    int signal[2];
    CHECK(r!=MAP_FAILED && !pipe(signal));
    int pid=fork();
    CHECK(pid>=0);
    if(!pid){
        close(fd);
        close(signal[1]);
        interact(http,tx,signal[0],r);
    }
    close(signal[0]);
    close(http);
    struct sample begin=""",
        ),
        (
            "            if(!calls) first=ns()-t;",
            """            if(!calls) {
                uint64_t f=ns();
                first=f-t;
                if(!tx) CHECK(write(signal[1],&f,sizeof f)==sizeof f);
                close(signal[1]);
            }""",
        ),
        (
            "    clock_row(cb);",
            """    int status;
    CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
    uint64_t finish=ns()-t;
    clock_row(cb);""",
        ),
        (
            '    puts("");',
            """    printf(" %llu",(unsigned long long)finish);
    for(unsigned i=0;i<GETS;i++) printf(" %llu %llu",(unsigned long long)r->start[i],(unsigned long long)r->done[i]);
    CHECK(!munmap(r,sizeof *r));
    puts("");""",
        ),
    ):
        check(src.count(a) == 1, a)
        src = src.replace(a, b)
    return src


def capture(case, frames, results):
    from eth06.sequence import analyse

    main, other = sorted(
        analyse(frames, case["size"])["connections"],
        key=lambda x: -x["directions"][0]["unique_B"],
    )
    a = main["directions"][0]
    _b, c = other["directions"]
    check(
        a["origin"] == "syn"
        and a["repeated_B"] == results[0]["retrans_B"]
        and c["unique_B"] > 0,
        "capture",
    )
    return {
        "unique_B": a["unique_B"],
        "segments": [
            (e["ns"], e["seq"], e["end"], e["repeated_B"], e["flags"])
            for e in a["events"]
            if e["payload_B"]
        ],
        "http": other,
    }


def acquire(lab, work):
    from sim07c.guest import run

    fields = ["finish"] + [f"{k}{i}" for i in range(24) for k in ("sent", "done")]
    with (
        patch.multiple(
            lowat, plan=plan, instrument=source, EXTRA=budget.FIELDS + fields
        ),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", capture),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "INTERACTIVE.md")


def relax_plan():
    from .copy import mirror_plan

    rows = mirror_plan()
    return [
        dict(c, warmup=j == 0)
        for i in (0, 10)
        for j, c in enumerate([rows[i]] + rows[i : i + 10])
    ]


def relax_source():
    return (
        source()
        .replace("#define GETS 24", "#define GETS 12")
        .replace("(i+1)*10000000ULL", "(i+1)*20000000ULL")
    )


def relax(lab, work):
    from sim07c.guest import run

    fields = ["finish"] + [f"{k}{i}" for i in range(12) for k in ("sent", "done")]
    with (
        patch.multiple(
            lowat,
            plan=relax_plan,
            instrument=relax_source,
            EXTRA=budget.FIELDS + fields,
        ),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", capture),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "RELAX.md")
