# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed producer geometry, variable TCP write readiness. QK-TCP only."""

import json
from collections import Counter
from hashlib import sha256
from unittest.mock import patch

from . import lowat, nonblock
from .transfer import HERE, check, digest

LIMITS = (0, 32768, 33501, 65536, 66269, 131072, 262144)
FIELDS = ["default_lowat"] + [
    f"{s}{i}" for i in range(128) for s in ("offset", "pre", "post")
]


def plan():
    rows = []
    for mode in range(3):
        for m in range(2):
            for r in [1, 2] if mode == 2 else range(6):
                order = list(range(7)) if r <= 2 else [3, 0, 4, 1, 6, 2, 5]
                if r % 2 == 0:
                    order.reverse()
                for j in [0] if r in (0, 5) else order:
                    rows.append(
                        {
                            "source": 0,
                            "size": 65536,
                            "count": 64,
                            "writes": 1,
                            "rate": 0,
                            "wire_mbps": 100,
                            "pause_ms": mode * 14 + m * 7 + j,
                            "rotation": r,
                            "mss": (1448, 1200)[m],
                            "limit": LIMITS[j],
                            "reader": ("ready", "paused", "hold")[mode],
                            "mode": "hold" if mode == 2 else "native",
                        }
                    )
    return rows


def instrument():
    src = nonblock.instrument()
    for a, b in (
        (
            "unsigned limits[]={0,16384,65536,262144}, setting=limits[idx%4];",
            """unsigned limits[]={0,32768,33501,65536,66269,131072,262144}, setting=limits[idx%7];
       unsigned requested=(idx/7)%2?1212:1460;
       unsigned atpoll[128]={0},pre[128]={0},post[128]={0},dflt=0;
       FILE *sys=fopen("/proc/sys/net/ipv4/tcp_notsent_lowat","r");
       CHECK(sys && fscanf(sys,"%u",&dflt)==1 && !fclose(sys));""",
        ),
        (
            "if (!tx) {\n        struct sockaddr_in local",
            """if(tx && requested<1460) CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_MAXSEG,&requested,sizeof requested));
    if (!tx) {
        struct sockaddr_in local""",
        ),
        ("idx>=4", "idx/14==1"),
        (
            "struct pollfd p=",
            """CHECK(waits<128);
                            atpoll[waits]=i*size+off;
                            CHECK(!ioctl(fd,SIOCOUTQNSD,pre+waits));
                            struct pollfd p=""",
        ),
        (
            "waits++;",
            """CHECK(!ioctl(fd,SIOCOUTQNSD,post+waits));
                            waits++;""",
        ),
        (
            '    puts("");',
            """    printf(" %u",dflt);
    for(unsigned j=0;j<128;j++) printf(" %u %u %u",atpoll[j],pre[j],post[j]);
    puts("");""",
        ),
    ):
        check(src.count(a) == 1, a)
        src = src.replace(a, b)
    return src


def capture(case, frames, results):
    from eth06.sequence import analyse

    (c,) = analyse(frames, case["size"])["connections"]
    data = c["directions"][0]
    check(
        data["origin"] == "syn" and data["repeated_B"] == results[0]["retrans_B"],
        "capture",
    )
    events = [
        (e["ns"], e["seq"], e["end"], e["repeated_B"], e["flags"])
        for e in data["events"]
        if e["payload_B"]
    ]
    return {"unique_B": data["unique_B"], "segments": events}


def acquire(lab, work):
    from sim07c.guest import run

    class Tail(run.Conditioner):
        def __init__(self, case):
            super().__init__(case)
            if self.mode == "hold":
                self.period = 1048576

    src = instrument()
    with (
        patch.multiple(
            lowat,
            plan=plan,
            instrument=lambda: src,
            EXTRA=nonblock.EXTRA + nonblock.FIELDS + FIELDS,
        ),
        patch.multiple(run, summary=capture, Conditioner=Tail),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "BOUNDARY.md")


def compact(d):
    """Retain every short original and every overlap. Full originals fill the gaps."""
    t, r = d["results"]
    cfg = d["case"]
    m = cfg["mss"]
    for row in (t, r):
        for k in FIELDS[1:]:
            if (
                int(k.removeprefix("offset").removeprefix("pre").removeprefix("post"))
                >= row["waits"]
            ):
                check(row.pop(k) == 0, "padding")
    trace = d["trace"]
    edge = 0
    short = []
    dup = []
    hist = {}
    for _, a, b, n, _ in trace.pop("segments"):
        check(0 <= a < b and b - a <= m and a <= edge and n == min(edge, b) - a, "tcp")
        edge = max(edge, b)
        hist[str(b - a)] = hist.get(str(b - a), 0) + 1
        if n:
            dup.append([a, b, n])
        elif b - a < m:
            short.append([a, b])
    trace.update(payload_hist=hist, short=short, dup=dup)
    return d


def inspect(d):
    from .transport import summarize

    t = d["results"][0]
    cfg = d["case"]
    row = summarize("boundary", d)
    trace = d["trace"]
    m = cfg["mss"]
    limit = cfg["limit"]
    check(
        t["default_lowat"] == 4294967295
        and t["lowat"] == limit
        and t["reads"] == 64
        and t["syscalls"] == 64 + t["partial"],
        "settings",
    )
    check(
        d["link"]["held_from_B"] == (4194304 if cfg["mode"] == "hold" else None), "hold"
    )
    dup = trace["dup"]
    check(sum(n for a, b, n in dup) == t["retrans_B"], "retrans")
    ends = {}
    edge = 0
    for a, b in sorted(
        trace["short"]
        + [[a + n, b] for a, b, n in dup if a + n < b]
        + [[4194304, 4194304]]
    ):
        check(a >= edge and (a - edge) % m == 0 and 0 <= b - a < m, "originals")
        ends.update((j, m) for j in range(edge + m, a + 1, m))
        if a < b:
            ends[b] = b - a
        edge = b
    check(sum(ends.values()) == 4194304, "stream")
    if all(b - a == n for a, b, n in dup):
        check(
            Counter(ends.values()) + Counter(b - a for a, b, n in dup)
            == {int(k): v for k, v in trace["payload_hist"].items()},
            "sizes",
        )
    w = t["waits"]
    stops = [t[f"offset{i}"] for i in range(w)]
    check(stops == sorted(stops) and all(0 < a < 4194304 for a in stops), "poll order")
    internal = {x for x in stops if x % 65536}
    row.update(
        profile=cfg["reader"] + str(m),
        arm=str(limit),
        short=len(trace["short"]),
        block_ends=sum(x % 65536 == 0 for x in ends),
        write_tail=sum(x % 65536 == 0 and n == 65536 % m for x, n in ends.items()),
        mid_tail=sum(x % 65536 == 32768 and n == 32768 % m for x, n in ends.items()),
        remainder64=list(ends.values()).count(65536 % m),
        remainder32=list(ends.values()).count(32768 % m),
        final_B=ends[4194304],
        dup_final=sum(b == 4194304 for a, b, n in dup),
        interrupted=len(internal),
        aligned=sum(x in ends for x in internal),
        aligned_short=sum(ends.get(x, m) < m for x in internal),
        first_poll=stops[0] if stops else 0,
        at_limit=sum(x % 65536 == limit % 65536 for x in internal),
        at_half=sum(x % 65536 == (limit // 2) % 65536 for x in internal),
        threshold_tail=sum(n == limit % m for n in ends.values()),
        half_tail=sum(n == (limit // 2) % m for n in ends.values()),
        below=sum(t[f"post{i}"] * 2 < limit for i in range(w)) if limit else 0,
        above=sum(t[f"pre{i}"] >= limit for i in range(w)) if limit else 0,
    )
    return row


def extract(root):
    data = {}
    for name in ("boundary", "producer", "reuse"):
        path = root / name
        src = path / "guest.jsonl"
        rows = []
        for line in src.read_bytes().splitlines():
            item = json.loads(line)
            if name == "boundary":
                compact(item)
            else:
                del item["trace"]["overlap_sample"]
            rows.append(item)
        data[name] = {
            "rows": rows,
            "origin": digest(src),
            "sources": json.loads((path / "sources.json").read_bytes()),
        }
    return data


def report(data):
    from . import producer, reuse, transport

    out = {}
    for name, mod in [("boundary", None), ("producer", producer), ("reuse", reuse)]:
        src = data[name]["sources"]
        check(
            src["plan"] == digest(HERE / (name.upper() + ".md"))
            and src["eth06/qk_tcp/endpoint.c"]
            == sha256((mod.instrument() if mod else instrument()).encode()).hexdigest(),
            "pins",
        )
        rows = [(mod.inspect if mod else inspect)(x) for x in data[name]["rows"]]
        check(
            [x["case"] for x in data[name]["rows"]] == (mod.plan() if mod else plan()),
            "order",
        )
        out[name] = {
            "rows": rows,
            "profiles": {
                p: transport.compare(
                    name,
                    [r for r in rows if r["profile"] == p],
                    "single" if mod is reuse else "64/64" if mod else "0",
                )
                for p in sorted({r["profile"] for r in rows})
                if not p.startswith("hold")
            },
        }
    return out
