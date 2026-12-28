# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the unmodified PLAIN service series with an independent, finite guest workload."""
import base64
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from unittest.mock import patch

from mem04 import plain
from sim07c.half import check, digest

HERE = Path(__file__).resolve().parent
PLAN = "6aacd085da22f5fa08a9a6d43210665a5c59c2a7173dcdae87c077108dbe0132"
EXPECTED = sha256()
for i in range(2048):
    EXPECTED.update(i.to_bytes(4,"little") + bytes(16380))
HASH = EXPECTED.hexdigest()


def acquire(work, index):
    import net_guest
    import services
    check(os.sched_getaffinity(0) == {2,3}, "host affinity")
    check(digest(work/"competition.md")==PLAN==digest(HERE/"smb_plan.md"), "protocol")
    path = work/f"sm{index:02}"
    meta = dict(index=index, affinity=[2,3], hash_program=digest(work/"hash"),
                hash_source=digest(HERE/"smb_hash.c"), runner=digest(Path(__file__)),
                plain=digest(Path(plain.__file__)), plan=PLAN)
    setup0 = services.Services.setup
    sample0 = net_guest.sample
    samples = 0

    def setup(self, ctx):
        setup0(self, ctx)
        encoded = base64.b64encode(gzip.compress((work/"hash").read_bytes(),mtime=0)).decode()
        for i in range(0,len(encoded),700):
            ctx.sh(f"echo {encoded[i:i+700]} >>/run/qkb.b64")
        result = ctx.sh("base64 -d /run/qkb.b64 | gunzip >/run/qkb && chmod 700 /run/qkb && "
                        f"echo '{meta['hash_program']}  /run/qkb' | sha256sum -c - && "
                        "sha256sum /usr/lib/libnettle.so.8")
        meta["nettle"] = re.search(r"(?m)^([a-f0-9]{64})  /usr/lib/libnettle.so.8$",result)[1]

    def sample(ctx):
        nonlocal samples
        data = sample0(ctx)
        if not samples:
            ctx.sh("/run/qkb </dev/null >/run/qkb.log 2>&1 & qkbpid=$!; "
                   "while ! test -s /run/qkb.log; do kill -0 $qkbpid || exit 1; done; "
                   "grep -q '^BASE ' /run/qkb.log", timeout=5)
        else:
            check(samples == 1, "sample order")
            raw = ctx.sh("wait $qkbpid && cat /run/qkb.log")
            lines = [s.split() for s in raw.splitlines() if s.startswith(("BASE ","EDGE ","FINAL "))]
            check(lines[0][0]=="BASE" and lines[-1][0]=="FINAL", "guest output")
            meta["base"] = list(map(int,lines[0][1:]))
            meta["edges"] = [list(map(int,r[1:])) for r in lines[1:-1] if r[0]=="EDGE"]
            meta["elapsed_ns"], meta["cpu_ns"] = map(int,lines[-1][1:3])
            meta["digest"] = lines[-1][3]
            (path/"competition.json").write_text(json.dumps(meta,sort_keys=True)+"\n")
            check(meta["digest"]==HASH,"guest hash")
            print("SHA256 OK",meta["edges"][:5], flush=True)
        samples += 1
        return data

    with patch.object(services.Services,"setup",setup),patch.object(net_guest,"sample",sample):
        plain.acquire(work,index)
    check(samples==2,"guest sample count")
