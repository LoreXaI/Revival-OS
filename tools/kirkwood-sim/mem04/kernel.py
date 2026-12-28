# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-TCP. Serial UP guest only, isolated from the lab reference."""

import json
from unittest.mock import patch

from . import boundary, budget, lowat, transfer
from .kernel_patch import ORIGINAL
from .transfer import HERE, check, digest

KERNEL = "874e9d75b0b126d55b8b282b66c569ad430263a535de6ad61449a2e73a8b7a62"


def plan():
    rows = [
        x
        for x in budget.plan()
        if x["size"] == 65536
        or (x["size"] > 65536 and x["rotation"] == 1 and x["pause_ms"] in (0, 6))
    ]
    check(len(rows) == 29 and all(x["source"] == 0 for x in rows), "probe scope")
    return rows


def instrument(src):
    marker = "    struct sample final=read_state(fd);"
    check(src.count(marker) == 1, "budget marker")
    return src.replace(
        marker,
        marker
        + """
    if (tx) {
        char line[256];
        FILE *g=fopen("/proc/mem04","r");
        CHECK(g);
        while (fgets(line,sizeof line,g)) fputs(line,stdout);
        CHECK(feof(g) && !fclose(g));
    }
""",
    )


def acquire(lab, work, zimage):
    from sim07c.guest import run

    check(digest(zimage) == KERNEL, "diagnostic")
    src = instrument(budget.instrument())
    original = run.command

    def command(p, *args):
        return original(dict(p, kernel=zimage), *args)

    with (
        patch.multiple(lowat, plan=plan, instrument=lambda: src, EXTRA=budget.FIELDS),
        patch.object(transfer, "EXTRA", []),
        patch.multiple(run, summary=boundary.capture, command=command),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "BUDGET.md")
    path = work / "sources.json"
    pins = json.loads(path.read_bytes())
    check(pins["kernel"] == ORIGINAL, "base")
    pins.update(
        diagnostic=KERNEL,
        kernel_plan=digest(HERE / "KERNEL.md"),
        probe=digest(HERE / "kernel_probe.inc"),
        kernel_patch=digest(HERE / "kernel_patch.py"),
    )
    path.write_text(json.dumps(pins, sort_keys=True, indent=2) + "\n")


SKB_FIELDS = (
    "seq",
    "len",
    "truesize",
    "data_len",
    "headroom",
    "end",
    "frags",
    "packets",
)
EDGE_FIELDS = (
    "sndbuf",
    "queued",
    "una",
    "nxt",
    "write",
    "wnd",
    "max_window",
    "cwnd",
    "lowat",
    "effective",
    "shrink",
    "count",
    "rtx",
)
RETURN_FIELDS = ("call", "request", "copied", "site", "size_goal", "mss", "wait", "ret")


def parse(lines):
    records = iter(line.split() for line in lines if line.startswith("M4"))

    def consume(tag, keys):
        row = next(records, None)
        check(row and row[0] == tag and len(row) == 1 + len(keys), tag)
        return dict(zip(keys, map(int, row[1:]), strict=True))

    def edge():
        row = consume("M4Q", EDGE_FIELDS)
        n, r = row.pop("count"), row.pop("rtx")
        check(0 <= r <= n <= 512, "truncated")
        skbs = [consume("M4S", SKB_FIELDS) for _ in range(n)]
        row.update(rtx=skbs[:r], pending=skbs[r:])
        return row

    output = []
    for header in records:
        check(header[0] == "M4H" and len(header) == 5, "header")
        i, calls, partial, eagain = map(int, header[1:])
        check(i == len(output) and calls > 0, "ordinal")
        row = {"calls": calls}
        for name, flag in (("partial", partial), ("eagain", eagain)):
            check(flag in (0, 1), "presence")
            event = None
            if flag:
                event = consume("M4R", RETURN_FIELDS)
                event.update(before=edge(), after=edge())
            row[name] = event
        output.append(row)
    return output


def extract(work):
    sources = json.loads((work / "sources.json").read_bytes())
    check(
        sources["kernel"] == ORIGINAL and sources["diagnostic"] == KERNEL, "guest image"
    )
    check(digest(HERE / "kernel_probe.inc") == sources["probe"], "source")
    check(
        (work / "eth06/qk_tcp/endpoint.c").read_text()
        == instrument(budget.instrument()),
        "endpoint",
    )
    snapshot = parse((work / "guest.log").read_text().splitlines())
    captures = map(json.loads, (work / "guest.jsonl").read_text().splitlines())
    for d, entry, cfg in zip(snapshot, captures, plan(), strict=True):
        check(entry["case"] == cfg, "campaign")
        tx, rx = entry["results"]
        d.update(
            case=cfg, sender=tx, receiver=rx, drops=entry["link"]["dropped_frames"]
        )
    return {
        "cases": snapshot,
        "sources": sources,
        "raw": {
            k: digest(work / k) for k in ("guest.log", "guest.jsonl", "sources.json")
        },
    }


def balance(edge):
    charge = 0
    seq = edge["una"]
    for queue, limit in (("rtx", edge["nxt"]), ("pending", edge["write"])):
        for skb in edge[queue]:
            check(
                skb["seq"] == seq
                and 0 <= skb["data_len"] <= skb["len"] <= skb["truesize"],
                "skb",
            )
            charge += skb["truesize"]
            seq += skb["len"]
        check(seq == limit, queue)
    check(charge == edge["queued"], "truesize")


def reason(event):
    """Ordinary QK-TCP IPv4, MSG_DONTWAIT and no splice, repair or zerocopy."""
    before = event["before"]
    after = event["after"]
    for edge in (before, after):
        balance(edge)
    check(event["wait"] == -11 and event["site"] == 1, "unexpected wait path")
    check(before["write"] == after["write"], "post-push sequence")
    lowat = before["write"] - before["nxt"] >= before["effective"]
    if before["queued"] >= before["sndbuf"]:
        return "sndbuf+lowat" if lowat else "sndbuf"
    check(lowat, "no reason")
    return "lowat"


def report(data):
    from collections import Counter

    check(data["sources"]["diagnostic"] == KERNEL, "build")
    totals = {k: Counter() for k in ("partial", "eagain")}
    changed = Counter()
    partials = []
    errors = 0
    for i, (row, cfg) in enumerate(zip(data["cases"], plan(), strict=True)):
        check(row["case"] == cfg, "plan")
        t = row["sender"]
        errors += int(
            bool(
                row["drops"]
                or any(
                    endpoint[key]
                    for endpoint in (t, row["receiver"])
                    for key in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
                )
            )
        )
        check(row["calls"] == t["syscalls"] + t["polls"], "syscalls")
        for name, endpoint, counts in (
            ("partial", "part", t["partial"]),
            ("eagain", "stop", t["polls"]),
        ):
            event = row[name]
            check(bool(event) == bool(counts), name)
            if not event:
                totals[name]["absent"] += 1
                continue
            before, after = event["before"], event["after"]
            cause = reason(event)
            totals[name][cause] += 1
            check(
                0 < event["call"] <= row["calls"] and event["mss"] == cfg["mss"], "call"
            )
            check(before["lowat"] == t["lowat"], "lowat")
            changed[name] += int(after["queued"] != t[endpoint + "_queued"])
            if name == "eagain":
                check(
                    event["copied"] == 0
                    and event["ret"] == -11
                    and before["write"] == t["prior_bytes"],
                    "errno",
                )
            else:
                check(0 < event["copied"] == event["ret"] < event["request"], "partial")
                if event["call"] == 1:
                    check(
                        before["write"] == event["copied"] == t["firstbytes"], "first"
                    )
                partials.append(
                    {
                        "i": i,
                        "call": event["call"],
                        "mss": event["mss"],
                        "size_goal": event["size_goal"],
                        "reason": cause,
                        **{
                            k: before[k]
                            for k in (
                                "sndbuf",
                                "queued",
                                "nxt",
                                "write",
                                "max_window",
                                "effective",
                            )
                        },
                        "rtx_count": len(before["rtx"]),
                        "pending_count": len(before["pending"]),
                    }
                )
    return {
        "cases": len(data["cases"]),
        "nic_or_link_errors": errors,
        "reasons": {k: dict(v) for k, v in totals.items()},
        "queued_differs_in_user": dict(changed),
        "partials": partials,
    }
