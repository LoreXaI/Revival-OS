# SPDX-License-Identifier: GPL-3.0-or-later
"""G10. Native TCP across one suspended FIFO with varying initial workload."""

import json
from unittest.mock import patch

from . import bridge, delivery, pressure
from .delivery import HERE, QK, check, digest

SLOT = bridge.SLOT
LIMIT = 24 * SLOT
TARGET = bridge.LO + 30 * 1448
LEVELS = (0, 4, 8, 9, 10, 12, 16, 24)
DISK = "81fbef81d5567c32a2f504032532c4399f17b8d9358dee940eba87a0daed1330"


def plan():
    matrix = [("start", 0, 0)]
    matrix.extend(("grid", q, ms) for ms in (0, 35) for q in LEVELS)
    matrix.append(("end", 0, 0))
    return [
        dict(pressure.case(src, name), size=65536, depth=24, initial=q, stop_ms=ms)
        for src in (0, 1)
        for name, q, ms in (matrix if src == 0 else matrix[::-1])
    ]


def acquire(lab, work):
    import asyncio
    from contextlib import redirect_stderr, redirect_stdout

    from . import guest

    fixture = work.parent / "g8"
    sources = json.loads((fixture / "sources.json").read_bytes())
    check(sources["disk/disk.ext4"] == DISK, "G8")
    for item in ("disk/seed.dtb", "disk/disk.ext4", "disk/root/init"):
        check(digest(fixture / item) == sources[item], "fixture")
    for key in ("qemu", "system_arm", "kernel", "kconfig", "dtb"):
        check(digest(lab / guest.inputs.LAB[key]) == sources[key], "input")
    for key, path in (
        ("guest", HERE / "guest.py"),
        ("link", QK / "eth06/qk_tcp/link.py"),
        ("run", QK / "eth06/qk_tcp/run.py"),
    ):
        check(digest(path) == sources[key], "code")
    work.mkdir(mode=0o700)
    sources.update(
        plan=digest(HERE / "TRANSITION.md"), acquisition=digest(HERE / "transition.py")
    )
    (work / "acquisition.py").write_bytes((HERE / "transition.py").read_bytes())
    (work / "sources.json").write_text(
        json.dumps(sources, indent=2, sort_keys=True) + "\n"
    )

    class Bridge(guest.Bridge):
        resume = None

        def serve(self, arrival, cost):
            if self.resume is None and self.rows[-1]["edge"] == TARGET:
                check(self.out <= arrival, "prior workload")
                self.resume = arrival + self.case["stop_ms"] * 1000000
                self.out = self.resume + self.case["initial"] * SLOT
            return super().serve(max(arrival, self.resume or 0), cost)

        def metrics(self):
            check(self.resume is not None, "no event")
            return dict(super().metrics(), resume_ns=self.resume - self.origin)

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
            FIELDS=run.FIELDS + delivery.EXTRA + pressure.EXTRA,
        ),
    ):
        asyncio.run(run.run(lab, fixture / "disk", plan()))
    check(digest(fixture / "disk/disk.ext4") == DISK, "base")


def extract(work):
    path = work / "guest.jsonl"
    result = bridge.extract(path)
    sources = json.loads((work / "sources.json").read_bytes())
    check(digest(work / "acquisition.py") == sources["acquisition"], "code")
    result.update(schema="sim07c-transition-witness-v1", sources=sources)
    for x, line in zip(result["cases"], path.read_bytes().splitlines(), strict=True):
        a = json.loads(line)
        tx, rx = a["results"][:: 1 - 2 * x["case"]["source"]]
        x.update(
            resume_ns=a["link"]["resume_ns"],
            reord_seen=tx["reord_seen"],
            rto=tx["rto_count"],
            rx_rto=rx["rto_count"],
            first4=rx["first_ns3"],
            ends=[rx[f"end_ns{i}"] for i in range(12)],
        )
    return result


def replay(data, initial, stop_ms):
    """Residual work, in ns. Do not serve anything during suspension."""
    pending = last = peak = 0
    resume = None
    served = []
    for p in data:
        now = p["wire_ns"]
        check(now > last, "order")
        elapsed = now - max(last, resume or 0)
        pending = max(0, pending - max(0, elapsed))
        if resume is None and p["edge"] == TARGET:
            check(not pending, "backlog")
            resume = now + stop_ms * 1000000
            pending = initial * SLOT
        last = now
        cost = (p["B"] + 90) * 80
        if pending + cost > LIMIT:
            served.append(None)
        else:
            pending += cost
            served.append(max(now, resume or 0) + pending)
        peak = max(peak, pending)
    check(resume is not None, "trigger")
    return served, resume, peak // 80


def assess(x):
    from itertools import pairwise

    from qk01.eth06.sequence import _insert

    info = bridge.episode(x)
    c = x["case"]
    rows = [dict(zip(bridge.FIELDS, r, strict=True)) for r in x["rows"]]
    data = [p for p in rows if p["B"]]
    served, resume, peak = replay(data, c["initial"], c["stop_ms"])
    check(
        resume == x["resume_ns"] and not x["cross_served"] and not x["cross_drop"],
        "setup",
    )
    spans = []
    fifo = []
    dropped = [0, 0]
    before = [0, 0]
    copies = []
    tail = []
    for p, t in zip(data, served, strict=True):
        check(
            p["service_ns"] == t and (p["out_ns"] is None) == (t is None), "admission"
        )
        if t is not None:
            check(p["out_ns"] >= t, "early")
            fifo.append(p["out_ns"])
        duplicate = bool(_insert(spans, p["edge"], p["edge"] + p["B"]))
        dropped[duplicate] += int(t is None)
        before[duplicate] += int(p["edge"] >= TARGET and p["wire_ns"] < resume)
        if duplicate:
            copies.append(p)
        if p["edge"] + p["B"] == bridge.HI:
            tail.append(p)
    check(fifo == sorted(fifo) and tail, "FIFO")
    check(len(copies) == x["retr"] and sum(dropped) == x["drops"], "balance")
    check(
        len(x["ends"]) == 12
        and len(x["errors"]) == 2
        and all(len(e) == 4 for e in x["errors"]),
        "count",
    )
    gaps = [b - a for a, b in pairwise([0] + x["ends"])]
    check(min(gaps) >= 0 and x["ends"][2] <= x["first4"] <= x["ends"][3], "reader")
    dsack = any(
        p["sack"]
        and p["sack"][0] == [tail[0]["edge"], bridge.HI]
        and p["edge"] >= bridge.HI
        and len(tail) > 1
        and tail[1]["out_ns"] is not None
        and p["in_ns"] > tail[1]["out_ns"]
        for p in rows
    )
    return {
        "source": c["source"],
        "scenario": c["scenario"],
        "initial": c["initial"],
        "stop_ms": c["stop_ms"],
        "peak_wire_B": peak,
        "before_resume": before,
        "lost_originals": dropped[0],
        "lost_copies": dropped[1],
        "tail_sent": [p["out_ns"] is not None for p in tail],
        "tail_dsack_after": dsack,
        "first_copy_B": copies[0]["B"] if copies else None,
        "first_copy_to_resume_ns": resume - copies[0]["wire_ns"] if copies else None,
        "clean": not any(map(any, x["errors"])) and not x["rx_rto"],
        "gap34_ns": gaps[3],
        "inside4_ns": x["ends"][3] - x["first4"],
        "max_gap_ns": max(gaps),
        "ack4_ns": info["ack_in_ns"] - data[0]["in_ns"],
        **{
            k: x[k]
            for k in (
                "retr",
                "repeated_B",
                "dsack",
                "probes",
                "rto",
                "ooo",
                "late_ns",
                "reord_seen",
            )
        },
    }


def report(data):
    check(
        data["schema"] == "sim07c-transition-witness-v1"
        and data["fields"] == bridge.FIELDS,
        "schema",
    )
    check(
        data["sources"]["disk/disk.ext4"] == DISK
        and [x["case"] for x in data["cases"]] == plan(),
        "plan",
    )
    rows = [assess(x) for x in data["cases"]]
    return {
        "schema": "sim07c-transition-v1",
        "guest": True,
        "fit_allowed": False,
        "origin": data["origin"],
        "rows": rows,
        "blocks": len(rows) * 12,
        "clean": sum(r["clean"] for r in rows),
        "pauses_ge500ms": sum(r["max_gap_ns"] >= 500000000 for r in rows),
    }
