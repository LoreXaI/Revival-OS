# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-TCP extension. File in memory is private to the sender until drained."""

import json
from pathlib import Path

from sim07c.delivery import ORIGIN, QK, check, digest

HERE = Path(__file__).parent
CLOCK = ["user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal"]
EXTRA = [
    "reads",
    "first_return",
    "drain",
    "cpu_ns",
    *CLOCK,
    *[f"d{i}" for i in range(64)],
]


def plan():
    rows = []
    for rate in (0, 8):
        for rnd in range(6):
            order = [1] if rnd in (0, 5) else [(i + rnd - 1) % 4 for i in range(4)]
            for method in order:
                rows.append(
                    {
                        "source": 0,
                        "size": 65536,
                        "count": 64,
                        "writes": 1,
                        "rate": rate,
                        "wire_mbps": 100,
                        "pause_ms": method,
                        "rotation": rnd,
                    }
                )
    return rows


def instrument():
    path = QK / "eth06/qk_tcp/endpoint.c"
    check(digest(path) == ORIGIN, "source")
    code = path.read_text()
    edits = [
        (
            "#include <arpa/inet.h>",
            """#include <arpa/inet.h>
#include <sys/mman.h>
#include <sys/sendfile.h>""",
        ),
        (
            "static void transfer(",
            """static void clock_row(unsigned long *c) {
    FILE *f=fopen("/proc/stat","r");
    CHECK(f && fscanf(f,"cpu %lu %lu %lu %lu %lu %lu %lu %lu",c,c+1,c+2,c+3,c+4,c+5,c+6,c+7)==8);
    CHECK(!fclose(f));
}
static uint64_t cpu_time(void) {
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t));
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void transfer(""",
        ),
        (
            "    unsigned release=size*writes;",
            """    unsigned release=size*writes;
    unsigned mode=pause_ms;
    pause_ms=0;
    CHECK(mode<4 && count==64 && writes==1 && size==65536 && !load && sysconf(_SC_CLK_TCK)==100);
    int input=-1;
    if (tx) {
        input=memfd_create("source",MFD_CLOEXEC);
        CHECK(input>=0);
        for(unsigned i=0;i<count;i++) {
            memcpy(expected,&i,sizeof i);
            CHECK(write(input,expected,size)==(ssize_t)size);
        }
    }""",
        ),
        (
            "    uint64_t start=ns(),lag=0,first=0;",
            """    unsigned reads=0;
    unsigned long ca[8],cb[8];
    uint64_t marks[64],ret=0;
    clock_row(ca);
    uint64_t cpu_start=cpu_time();
    uint64_t start=ns(),lag=0,first=0;""",
        ),
        (
            "                ssize_t k=tx?send(fd,expected+off,left,MSG_NOSIGNAL):recv(fd,buf+off,left,0);",
            """                ssize_t k;
                if (!tx) k=recv(fd,buf+off,left,mode==3 ? MSG_WAITALL : 0);
                else {
                    off_t at=i*size+off;
                    if (mode==2) k=sendfile(fd,input,&at,left);
                    else {
                        if (mode==0 && left>4096) left=4096;
                        CHECK(pread(input,buf,left,at)==(ssize_t)left);
                        reads++;
                        k=send(fd,buf,left,MSG_NOSIGNAL);
                    }
                }
                if (!ret) ret=ns()-start;""",
        ),
        (
            "        if (!i) first=ns();",
            """        marks[i]=ns()-start;
        if (!i) first=ns();""",
        ),
        (
            "    if (child) { kill",
            """    uint64_t drain=ns()-start,cpu=cpu_time()-cpu_start;
    clock_row(cb);
    if(tx) CHECK(!close(input));
    if (child) { kill""",
        ),
        (
            '    puts("");',
            """    printf(" %u %llu %llu %llu",reads,(unsigned long long)ret,
        (unsigned long long)drain,(unsigned long long)cpu);
    for(unsigned j=0;j<8;j++) printf(" %lu",cb[j]-ca[j]);
    for(unsigned j=0;j<count;j++) printf(" %llu",(unsigned long long)marks[j]);
    puts("");""",
        ),
    ]
    for a, b in edits:
        check(code.count(a) == 1, "anchor")
        code = code.replace(a, b)
    return code


def acquire(lab, work):
    import asyncio
    from contextlib import redirect_stderr, redirect_stdout
    from unittest.mock import patch

    from sim07c import delivery, guest

    with patch.object(delivery, "instrument", return_value=instrument()):
        delivery.build(lab, work)
    path = work / "sources.json"
    src = json.loads(path.read_bytes())
    src.update(plan=digest(HERE / "PLAN.md"), link=digest(QK / "eth06/qk_tcp/link.py"))
    path.write_text(json.dumps(src, sort_keys=True, indent=2) + "\n")
    with (
        (work / "guest.jsonl").open("x") as out,
        (work / "guest.log").open("x") as log,
        redirect_stdout(out),
        redirect_stderr(log),
        patch.object(guest.run, "FIELDS", guest.run.FIELDS + EXTRA),
    ):
        asyncio.run(guest.run.run(lab, work / "disk", plan()))
