# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent sender trial. Preserve the unsent suffix across POLLOUT."""

from unittest.mock import patch

from . import lowat
from .lowat import EXTRA
from .lowat import plan as original
from .transfer import HERE, check

FIELDS = ["waits", "partial", "after", "later", *[f"charge{i}" for i in range(64)]]


def plan():
    rows = original()
    return [r for r in rows if r["pause_ms"] % 4 in (0, 2)]


def instrument():
    src = lowat.instrument()
    for a, b in (
        (
            "#include <linux/sockios.h>",
            """#include <linux/sockios.h>
#include <linux/sock_diag.h>
#include <poll.h>
#include <errno.h>""",
        ),
        (
            "static void transfer(",
            """static unsigned charge(int fd) {
            uint32_t mem[SK_MEMINFO_VARS];
            socklen_t sl=sizeof mem;
            CHECK(!getsockopt(fd,SOL_SOCKET,SO_MEMINFO,mem,&sl) && sl>=4*(SK_MEMINFO_WMEM_QUEUED+1));
            return mem[SK_MEMINFO_WMEM_QUEUED];
        }
        static void transfer(""",
        ),
        (
            "    unsigned reads=0;",
            """    unsigned reads=0,waits=0,partial=0,wm[64]={0};""",
        ),
        (
            """                        CHECK(pread(input,buf,left,at)==(ssize_t)left);
                        reads++;
                        k=send(fd,buf,left,MSG_NOSIGNAL);""",
            """                        if (!off) {
                            CHECK(pread(input,buf,left,at)==(ssize_t)left);
                            reads++;
                        }
                        for(;;) {
                            k=send(fd,buf+off,left,MSG_NOSIGNAL|MSG_DONTWAIT);
                            if (k>=0) break;
                            CHECK(errno==EAGAIN);
                            struct pollfd p={.fd=fd,.events=POLLOUT};
                            CHECK(poll(&p,1,3000)==1 && (p.revents&POLLOUT));
                            waits++;
                        }
                        if(k>0 && (size_t)k<left) partial++;""",
        ),
        (
            "CHECK(!ioctl(fd,SIOCOUTQNSD,nsd+i));",
            "CHECK(!ioctl(fd,SIOCOUTQNSD,nsd+i)); wm[i]=charge(fd);",
        ),
        ("usleep(35000)", "usleep(70000)"),
        (
            "    if(tx) CHECK(!close(input));",
            """    unsigned after=0,later=0;
        if(tx) {
            after=charge(fd);
            CHECK(!usleep(50000));
            later=charge(fd);
            CHECK(!close(input));
        }""",
        ),
        (
            '    puts("");',
            """    printf(" %u %u %u %u",waits,partial,after,later);
        for(unsigned j=0;j<64;j++) printf(" %u",wm[j]);
        puts("");""",
        ),
    ):
        check(src.count(a) == 1, "init")
        src = src.replace(a, b)
    return src


def acquire(lab, work):
    src = instrument()
    with patch.multiple(lowat, plan=plan, instrument=lambda: src, EXTRA=EXTRA + FIELDS):
        lowat.acquire(lab, work, plan_file=HERE / "ASYNC.md")
