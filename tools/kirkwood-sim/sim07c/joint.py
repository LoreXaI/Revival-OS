# SPDX-License-Identifier: GPL-3.0-or-later
"""Inverse experiments on native guest TCP, deliberately selected drop maps."""

import asyncio
import json
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from . import delivery
from .delivery import HERE, check, digest

MSS = 1448
SIZE = 560 * MSS
EXTRA = ["data_in", "recoveries", "recovery_ms", "reorder", "cwnd"]


def instrument():
    src = delivery.instrument()
    for before, after in [
        ("expected[131072], buf[131072]", "expected[810880], buf[810880]"),
        (
            "count==12 && writes==1 && size==65536",
            "count==6 && writes==1 && size==810880",
        ),
        (
            "    if (!tx) {\n        struct sockaddr_in local",
            """    /* Only the disposable isolated guest. */
    int val=4194304;
    FILE *f=fopen(tx?"/proc/sys/net/core/wmem_max":"/proc/sys/net/core/rmem_max","w");
    CHECK(f && fprintf(f,"%d\\n",val)>0 && !fclose(f));
    CHECK(!setsockopt(fd,SOL_SOCKET,tx?SO_SNDBUF:SO_RCVBUF,&val,sizeof val));
    if (tx) CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_CONGESTION,"reno",4));
    if (!tx) {
        struct sockaddr_in local""",
        ),
        (
            "                ssize_t k=tx?",
            """                if (tx && i==5) {
                    if (off==0 || left==1448) {
                        int pending;
                        do {
                            CHECK(!ioctl(fd,TIOCOUTQ,&pending));
                            if (pending) usleep(1000);
                            CHECK(ns()-start<10000000000ULL);
                        } while (pending);
                    }
                    if (left>1448) left-=1448;
                }
                ssize_t k=tx?""",
        ),
        (
            '    puts("");',
            """    uint16_t rec;
    uint32_t duration,reorder;
    CHECK(len>=248);
    memcpy(&rec,u.data+242,2);
    memcpy(&duration,u.data+244,4);
    memcpy(&reorder,u.data+220,4);
    printf(" %u %u %u %u %u",u.info.tcpi_data_segs_in,(unsigned)rec,duration,reorder,u.info.tcpi_snd_cwnd);
    puts("");""",
        ),
    ]:
        check(src.count(before) == 1, "anchor")
        src = src.replace(before, after)
    return src


def plan(second=False):
    if second:
        return [
            {
                "size": SIZE,
                "writes": 1,
                "rate": 0,
                "wire_mbps": 100,
                "count": 6,
                "source": s,
                "mode": "native",
                "scenario": kind,
                "delay_ms": 15,
                "return_ms": delay,
                "pause_ms": 0,
            }
            for s in (0, 1)
            for kind, delay in [
                ("start", 0),
                ("one", 0),
                ("regular", 0),
                ("irregular", 0),
                ("one", 10),
                ("regular", 10),
                ("irregular", 10),
                ("retry", 0),
                ("end", 0),
            ]
        ]
    return [
        {
            "size": SIZE,
            "writes": 1,
            "rate": 0,
            "wire_mbps": 100,
            "count": 6,
            "source": s,
            "mode": "native",
            "scenario": kind,
            "delay_ms": delay,
            "pause_ms": 0,
        }
        for s in (0, 1)
        for kind, delay in [
            ("start", 75),
            ("one", 75),
            ("regular", 75),
            ("irregular", 75),
            ("no_tail", 75),
            ("one", 15),
            ("regular", 15),
            ("end", 15),
        ]
    ]


def drops(kind):
    if kind in ("start", "end"):
        return set()
    survive = {
        "one": range(525, 560),
        "no_tail": range(525, 560),
        "regular": range(15, 560, 16),
        "irregular": [i * 16 + (7 if i % 2 else 15) for i in range(35)],
    }[kind]
    d = {4 * 560 + i for i in range(560) if i not in survive}
    return d if kind == "no_tail" else d | {6 * 560 - 1}


def acquire(lab, work, second=False):
    from . import guest

    with patch.object(delivery, "instrument", return_value=instrument()):
        delivery.build(lab, work)
    path = work / "sources.json"
    sources = json.loads(path.read_bytes())
    sources["plan"] = digest(HERE / "JOINT.md")
    path.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")

    class Bridge(guest.Bridge):
        def __init__(self, case):
            super().__init__(case)
            kind = case["scenario"]
            self.reject = drops("regular" if kind == "retry" else kind)
            self.again = set()
            if second and self.reject:
                if kind == "retry":
                    self.reject.remove(6 * 560 - 1)
                    self.again.add(max(self.reject))
                else:
                    self.reject.remove(4 * 560)
                    self.again.add(6 * 560 - 1)

        def schedule(self, now, side, frame, queue):
            action = super().schedule(now, side, frame, queue)
            if action and action[1]:
                due, r = action
                if r["B"]:
                    if r["edge"] // MSS in self.reject:
                        j = r["edge"] // MSS
                        if j in self.again:
                            self.again.remove(j)
                        else:
                            self.reject.remove(j)
                        self.drop += 1
                        return None
                elif 0 < r["edge"] < 4 * SIZE:
                    return due + self.case["delay_ms"] * 1000000, r
                elif r["edge"] == 6 * SIZE and second:
                    return due + self.case["return_ms"] * 1000000, r
            return action

    run = guest.run
    with (
        (work / "guest.jsonl").open("x") as out,
        (work / "guest.log").open("x") as log,
        redirect_stdout(out),
        redirect_stderr(log),
        patch.multiple(
            run,
            Conditioner=Bridge,
            relay=guest.relay,
            forward=guest.forward,
            FIELDS=run.FIELDS + delivery.EXTRA + EXTRA,
        ),
    ):
        asyncio.run(run.run(lab, work / "disk", plan(second)))


def ranges(rows):
    runs = []
    for r in rows:
        a, n = r["edge"], r["B"]
        if runs and a == runs[-1][0] + runs[-1][1] * runs[-1][2] and n == runs[-1][1]:
            runs[-1][2] += 1
        else:
            runs.append([a, n, 1])
    return runs


def sample(obj, lo, total):
    from qk01.eth06.sequence import _insert

    case = obj["case"]
    tx, rx = obj["results"][:: 1 - 2 * case["source"]]
    trace, link = obj["trace"], obj["link"]
    rows = [r for r in link["rows"] if r["B"]]
    check(
        len(rows) == tx["data_segs_out"] and tx["mss_start"] == tx["mss_end"] == MSS,
        "TX",
    )
    spans = []
    copies = []
    original = []
    lost = []
    again = []
    for r in rows:
        n = _insert(spans, r["edge"], r["edge"] + r["B"])
        check(n == 0 or n == r["B"], "partial repeat")
        (copies if n else original).append(r)
        if r["out_ns"] is None:
            (again if n else lost).append(r)
    check(
        spans == [(0, total)]
        and trace["unique_B"] == total
        and len(copies) == tx["retrans"]
        and sum(r["B"] for r in copies) == tx["retrans_B"]
        and len(lost) + len(again) == link["dropped_frames"],
        "balance",
    )
    originals = [r for r in original if lo <= r["edge"] < lo + SIZE]
    check(
        len(originals) == 560
        and all(
            r["edge"] == lo + i * MSS and r["B"] == MSS for i, r in enumerate(originals)
        ),
        "alignment",
    )
    attempts = [r for r in copies if lo <= r["edge"] < lo + SIZE]
    region = (
        [r["in_ns"] for r in rows if lo - 164 * MSS <= r["edge"] < lo + SIZE + 360]
        if total > 6 * SIZE
        else []
    )
    return {
        "copy_ordinal_lost": [
            i for i, r in enumerate(copies, 1) if r["out_ns"] is None
        ],
        "retry_gap_ns": copies[-1]["in_ns"] - copies[-2]["in_ns"]
        if len(copies) > 1 and copies[-1]["edge"] == copies[-2]["edge"]
        else None,
        "frame42_ns": max(region) - min(region) if region else None,
        "case": case,
        "tx": {
            k: tx[k]
            for k in (
                "data_segs_out",
                "retrans",
                "retrans_B",
                "dsack_dups",
                "rto_count",
                "recoveries",
                "recovery_ms",
                "reorder",
                "cwnd",
                "global_loss_probes",
            )
        },
        "data_in": rx["data_in"],
        "ooo": rx["ooo"],
        "rx_faults": [
            [r[k] for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")]
            for r in (tx, rx)
        ],
        "copies": ranges(copies),
        "missing_originals": ranges(lost),
        "missing_copies": ranges(again),
        "release_late_ns": link["max_release_late_ns"],
        "region_B": [lo, lo + SIZE],
        "last_original_ns": originals[-1]["in_ns"],
        "first_copy_ns": attempts[0]["in_ns"] if attempts else None,
        "first_gap_repair_ns": attempts[0]["in_ns"] - originals[0]["in_ns"]
        if attempts
        else None,
        "original_hist": dict(sorted(Counter(r["B"] for r in original).items())),
    }


def extract(root):
    from . import volume

    result = {}
    for name in ("joint-g9", "joint-g9b", "joint-g9c"):
        full = name.endswith("c")
        series = volume.plan() if full else plan(name.endswith("b"))
        path = root / name / "guest.jsonl"
        sources = json.loads((path.parent / "sources.json").read_bytes())
        from hashlib import sha256

        check(
            sources["eth06/qk_tcp/endpoint.c"]
            == sha256(
                (volume.instrument() if full else instrument()).encode()
            ).hexdigest(),
            "endpoint",
        )
        cases = []
        with path.open() as f:
            for line, expected in zip(f, series, strict=True):
                obj = json.loads(line)
                check(obj["case"] == expected, "plan")
                cases.append(
                    sample(
                        obj,
                        volume.LO if full else 4 * SIZE,
                        volume.TOTAL if full else 6 * SIZE,
                    )
                )
        result[name] = {"origin": digest(path), "sources": sources, "cases": cases}
    return result


def report(series):

    result = {}
    for name, group in series.items():
        rows = []
        for c in group["cases"]:
            tx = c["tx"]
            diff = tx["data_segs_out"] - c["data_in"]
            clean = not any(map(any, c["rx_faults"]))
            matched = (
                diff == tx["retrans"] == 526
                and tx["retrans_B"] == 761648
                and tx["dsack_dups"] == 0
                and tx["rto_count"] == tx["recoveries"] == 1
                and c["ooo"] == 35
                and tx["reorder"] == 0
            )
            original = sum(n for _, _, n in c["missing_originals"])
            repeat = sum(n for _, _, n in c["missing_copies"])
            lo, hi = c["region_B"]
            if clean:
                check(diff == original + repeat, "delivery")
            check(
                sum(k for _, _, k in c["copies"]) == tx["retrans"]
                and sum(b * k for _, b, k in c["copies"]) == tx["retrans_B"],
                "repeat",
            )
            histogram = Counter(n for a, _, n in c["missing_originals"] if lo <= a < hi)
            rows.append(
                dict(
                    case=c["case"],
                    clean=clean,
                    match=clean and matched,
                    match_with_totals=clean and matched and c["data_in"] == 35545,
                    original_lost=original,
                    copy_lost=repeat,
                    difference=diff,
                    groups=dict(histogram),
                    all_before_first=c["first_copy_ns"] is not None
                    and c["first_copy_ns"] > c["last_original_ns"],
                    ooo=c["ooo"],
                    **tx,
                )
            )
        result[name] = {
            "rows": rows,
            "clean": sum(r["clean"] for r in rows),
            "match": sum(r["match"] for r in rows),
            "absolute": sum(r["match_with_totals"] for r in rows),
        }
    return result
