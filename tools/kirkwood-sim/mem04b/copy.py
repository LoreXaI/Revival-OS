# SPDX-License-Identifier: GPL-3.0-or-later
"""Two fixed jobs on the sender. One reader on an independent guest."""

from unittest.mock import patch

from mem04 import boundary, budget, lowat, step, transfer
from mem04.transfer import check

from .gate import HERE


def plan():
    return [
        c for c in step.plan() if c["size"] > 65536 and c["arm"] in ("auto", "2048")
    ]


def source():
    src = step.instrument()
    for a, b in (
        (
            "static void transfer(",
            (HERE / "copy.inc").read_text() + "\nstatic void transfer(",
        ),
        (
            "    clock_row(ca);",
            """    pid_t pid=0;
    int gate=-1;
    struct score zero={0},*s=tx ? prepare(fd,&gate,&pid) : &zero;
    clock_row(ca);""",
        ),
        (
            "    for(unsigned i=0;i<count;i++){",
            """    if(tx){
        CHECK(write(gate,&t,sizeof t)==sizeof t);
        close(gate);
    }
    for(unsigned i=0;i<count;i++){""",
        ),
        (
            "    clock_row(cb);",
            """    if(tx){
        int status;
        CHECK(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
    }
    uint64_t finish=ns()-t;
    clock_row(cb);""",
        ),
        (
            '    puts("");',
            """    printf(" %llu %llu %llu",(unsigned long long)finish,
           (unsigned long long)s->started,(unsigned long long)s->cpu);
    for(unsigned j=0;j<UNITS;j++) printf(" %llu",(unsigned long long)s->stamp[j]);
    if(tx) CHECK(!munmap(s,sizeof *s));
    puts("");""",
        ),
    ):
        check(src.count(a) == 1, a)
        src = src.replace(a, b)
    return src


def units():
    return int((HERE / "copy.inc").read_text().split("#define UNITS ")[1].split()[0])


def mirror_plan():
    rows = plan()
    for i in range(1, len(rows), 2):
        if i % 10 != 9:
            rows[i], rows[i + 1] = rows[i + 1], rows[i]
    return rows


def mirror_source():
    src = source()
    a = src.index("    pid_t pid=0;")
    b = src.index("    clock_row(ca);", a)
    setup = src[a:b].replace("prepare(fd,", "prepare(-1,")
    src = src[:a] + src[b:]
    check(src.count("    int fd=socket(AF_INET,SOCK_STREAM,0);") == 1, "socket")
    return src.replace(
        "    int fd=socket(AF_INET,SOCK_STREAM,0);",
        setup + "    int fd=socket(AF_INET,SOCK_STREAM,0);",
    ).replace("        close(fd);", "        if(fd>=0) close(fd);")


def confirm_plan():
    a, b = plan(), mirror_plan()
    return [c for i in [10, 0] for c in a[i : i + 9] + b[i + 1 : i + 10]]


def acquire(lab, work, series="copy"):
    from sim07c.guest import run

    sequence = {"copy": plan, "mirror": mirror_plan, "confirm": confirm_plan}[series]
    fields = ["finish", "started", "copy_cpu"] + [f"u{i}" for i in range(units())]
    with (
        patch.multiple(
            lowat,
            plan=sequence,
            instrument=source if series == "copy" else mirror_source,
            EXTRA=budget.FIELDS + fields,
        ),
        patch.object(transfer, "EXTRA", []),
        patch.object(run, "summary", boundary.capture),
    ):
        lowat.acquire(lab, work, plan_file=HERE / (series.upper() + ".md"))
