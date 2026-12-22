# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate a separate diagnostic TU from the unchanged, pinned MEM-02 net probe."""
from hashlib import sha256
from pathlib import Path
import sys

from ..net import prepare as net


def generate(out):
    def source(name, pin):
        b = (net.ROOT / name).read_bytes()
        if sha256(b).hexdigest() != pin:
            raise ValueError(name)
        return b.decode()

    source("prepare.py", "4e101c68e344f8739fe693c23dd3511be65deca0c596a025f7134095b4106d14")
    source("check.py", "8569b8bb9d52a8aa8a041163bd62755448d9afb2e1ced0534c7cff7a05bb74e4")
    probe = source("probe.c", "d6a9952e4e2a689fdb3674a155d87e88e166bddeed2d27cd5e2fd170cedaabd3")
    net.generate(out)
    tx = (out / "tx.c").read_text()
    obs = (out / "observe.h").read_text()
    # Only time the actual bind/accept4 calls inside the existing observers.
    obs = net.once(obs, "static int observed_bind", '#include "meter.h"\n\nstatic int observed_bind')
    obs = net.once(obs, "if (bind(fd, a, len))", "if (METER(BIND_PARENT, bind(fd, a, len)))")
    obs = net.once(obs, "int op = accept4(fd, a, len, flags);",
                   """int op = METER(accept_slot(fd), accept4(fd, a, len, flags));""")
    for slot, call in [
        ("START", "start(t, &p, key)"),
        ("SOCKET_PARENT", "socket(AF_ALG, SOCK_SEQPACKET | SOCK_CLOEXEC, 0)"),
        ("SET_KEY", "setsockopt(fd, SOL_ALG, ALG_SET_KEY, key, BLOCK)"),
        ("child_close", "close(sock)"),
        ("FINISH", "finish(t, &p)"),
        ("CLOSE_PARENT", "close(p->ecb)"),
        ("CLOSE_PARENT", "close(p->cbc)"),
    ]:
        tx = net.once(tx, call, f"METER({slot}, {call})")
    # Keep the original Nettle check outside TX. Emit the original fields under
    # a distinct schema so the frozen MEM-02 reader cannot admit this variant.
    probe = net.once(probe, '    printf("{', '    CHECK(report_setup());\n    printf("')
    probe = net.once(probe, 'mem02-s1-net-v1', 'mem02-s1-setup-v1')
    for name, body in [("tx.c", tx), ("observe.h", obs), ("setup.c", probe)]:
        (out / name).write_text(body)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
