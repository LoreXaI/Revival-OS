# SPDX-License-Identifier: GPL-3.0-or-later
"""Private resident producer, native socket limits. Vary pread and send independently."""

from unittest.mock import patch

from . import lowat, nonblock
from .transfer import HERE, check

ARMS = [(4, 64), (64, 64), (256, 64), (1024, 64), (256, 256), (1024, 1024)]


def plan():
    rows = []
    for paused in range(2):
        for r in range(6):
            order = list(range(6)) if r <= 2 else [2, 3, 1, 5, 0, 4]
            if r % 2 == 0:
                order.reverse()
            for j in [1] if r in (0, 5) else order:
                rows.append(
                    {
                        "source": 0,
                        "size": 65536,
                        "count": 64,
                        "writes": 1,
                        "rate": 0,
                        "wire_mbps": 100,
                        "pause_ms": paused * 6 + j,
                        "rotation": r,
                        "read_KiB": ARMS[j][0],
                        "send_KiB": ARMS[j][1],
                    }
                )
    return rows


def instrument():
    src = nonblock.instrument()
    a = "unsigned limits[]={0,16384,65536,262144}, setting=limits[idx%4];"
    check(a in src, "producer")
    src = src.replace(
        a,
        """unsigned setting=0;
        static unsigned char stage[1048576];
        unsigned chunks[]={4,64,256,1024,256,1024};
        unsigned block=chunks[idx%6]*1024, capacity=block<size?size:block;
        unsigned offer=idx%6<4?size:block;""",
    ).replace("idx>=4", "idx>=6")
    anchor = "    unsigned calls=0;"
    check(src.count(anchor) == 1, "calls")
    src = src.replace(
        anchor,
        anchor
        + """
    if (tx) {
        unsigned passed=0;
        for(unsigned base=0;base<count*size;base+=capacity) {
            for(unsigned k=0;k<capacity;k+=block){
                CHECK(pread(input,stage+k,block,base+k)==(ssize_t)block);
                reads++;
            }
            for(unsigned j=0;j<capacity;j+=offer) {
                for(unsigned pos=j;pos<j+offer;){
                    unsigned left=j+offer-pos;
                    ssize_t done=send(fd,stage+pos,left,MSG_NOSIGNAL|MSG_DONTWAIT);
                    if (done<0){
                        CHECK(errno==EAGAIN);
                        struct pollfd p={.fd=fd,.events=POLLOUT};
                        CHECK(poll(&p,1,3000)==1 && (p.revents&POLLOUT));
                        waits++;
                        continue;
                    }
                    CHECK(done>0);
                    calls++;
                    if((unsigned)done<left) partial++;
                    pos+=done;
                    uint64_t stamp=ns();
                    if(!ret) ret=stamp-start;
                    while ((passed+1)*size<=base+pos){
                        CHECK(passed<count);
                        marks[passed]=stamp-start;
                        if(!passed) first=stamp;
                        CHECK(!ioctl(fd,TIOCOUTQ,out+passed));
                        CHECK(!ioctl(fd,SIOCOUTQNSD,nsd+passed));
                        wm[passed]=charge(fd);
                        passed++;
                    }
                }
            }
        }
        CHECK(passed==64);
    } else""",
    )
    return src


def acquire(lab, work):
    src = instrument()
    with patch.multiple(
        lowat, plan=plan, instrument=lambda: src, EXTRA=nonblock.EXTRA + nonblock.FIELDS
    ):
        lowat.acquire(lab, work, plan_file=HERE / "PRODUCER.md")


def inspect(d):
    from .transport import summarize

    t = d["results"][0]
    cfg = d["case"]
    r, s = cfg["read_KiB"], cfg["send_KiB"]
    check(
        t["lowat"] == 0
        and t["reads"] == 4096 // r
        and t["syscalls"] == 4096 // s + t["partial"],
        "producer",
    )
    row = summarize("producer", d)
    row.update(arm=f"{r}/{s}", profile="ready" if cfg["pause_ms"] < 6 else "paused")
    return row
