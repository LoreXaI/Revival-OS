# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04B. An isolated ARM926 audit of the first ordinary write."""

import itertools
import json
from pathlib import Path
from unittest.mock import patch

from mem04 import boundary, budget, kernel, lowat, transfer
from mem04.kernel_patch import ORIGINAL
from mem04.transfer import check, digest

HERE = Path(__file__).resolve().parent
KERNEL = "1b3f0b6133bcf0a678c0ef762ded0e5d117fb40f86c5e648a2f78d7254234b0e"
EXPECT = "b011b08385d71c6630e8f6d9e390661c50241101bb13ab2a65f8656bdac9e837"
MODES = ("native", "delay", "inside", "inside_delay", "outside", "early_flush")
BUDGETS = (0, 256, 512, 544, 2048)
REQUEST = 1048712
RECORD = [
    "ns",
    "una",
    "nxt",
    "write",
    "sndbuf",
    "queued",
    "cwnd",
    "flight",
    "max_window",
    "backlog",
    "nospace",
    "locked",
    "tail",
    "detail",
    "detail2",
]


def plan():
    rows = []
    for arm, kib in zip((0, 3, 4, 5, 6), BUDGETS, strict=True):
        row = next(
            x for x in budget.plan() if x["pause_ms"] == arm and x["rotation"] == 1
        )
        for i, phase in enumerate(MODES):
            rows.append(
                {
                    **row,
                    "arm": str(kib) if kib else "auto",
                    "timing": phase,
                    "ack_ms": 12 if i in (1, 3) else 0,
                }
            )
    return rows


def instrument():
    src = kernel.instrument(budget.instrument())
    for marker, change in [
        (
            "unsigned requested=target/2;",
            "if (arm==5) target=544u*1024;\n    unsigned requested=target/2;",
        ),
        (
            "struct sample x=read_state(fd);",
            "if (!calls && !polls && (port-10001)%6==4) CHECK(!usleep(6000));\n                struct sample x=read_state(fd);",
        ),
    ]:
        check(src.count(marker) == 1, "marker")
        src = src.replace(marker, change)
    return src


def acquire(lab, work, zimage):
    from sim07c.guest import run

    check(digest(zimage) == KERNEL, "variant")
    check_plan()
    original = run.command

    def command(p, *args):
        return original(dict(p, kernel=zimage), *args)

    class Delay(run.Conditioner):
        def when(self, ns, side, frame):
            count = self.acks
            due = super().when(ns, side, frame)
            if self.acks != count and self.case["ack_ms"]:
                due = self.due[side] = max(due, ns + 1000000 * self.case["ack_ms"])
                self.max_target = max(self.max_target, due - ns)
            return due

    with (
        patch.multiple(lowat, plan=plan, instrument=instrument, EXTRA=budget.FIELDS),
        patch.object(transfer, "EXTRA", []),
        patch.multiple(
            run, summary=boundary.capture, command=command, Conditioner=Delay
        ),
    ):
        lowat.acquire(lab, work, plan_file=HERE / "ack.md")
    path = work / "sources.json"
    pins = json.loads(path.read_bytes())
    check(pins["kernel"] == ORIGINAL, "base")
    pins.update(
        mem04=kernel.KERNEL,
        diagnostic=KERNEL,
        plan=EXPECT,
        probe=digest(HERE / "ack_probe.inc"),
        patch=digest(HERE / "ack_patch.py"),
    )
    path.write_text(json.dumps(pins, sort_keys=True, indent=2) + "\n")


def forecast(budget_B, rtx=2):
    """Fixed first-window geometry from MEM-04. No dynamic observation as input."""
    mss = 1448
    first = 10 * mss
    goal = 65160 // (2 * mss) * mss
    count = 0
    while True:
        count += 1
        copied = min(first + count * goal, REQUEST)
        charge = copied + (rtx + count) * 768
        if copied == REQUEST or charge >= budget_B:
            return {"copied": copied, "count": count, "charge": charge}


def check_plan():
    from hashlib import sha256

    brief = (HERE / "ack.md").read_bytes().split(b"\n## Esito")[0]
    check(sha256(brief).hexdigest() == EXPECT, "protocol")


def parse(lines):
    traces = []
    events = iter(line.split() for line in lines if line.startswith(("ABH ", "ABE ")))
    for header in events:
        check(len(header) == 3 and header[0] == "ABH", "header")
        i, n = map(int, header[1:])
        check(len(traces) == i and 0 < n <= 512, "truncated")
        rows = []
        for _ in range(n):
            line = next(events, None)
            check(line and len(line) == 2 + len(RECORD) and line[0] == "ABE", "event")
            rows.append([line[1], *map(int, line[2:])])
        traces.append(rows)
    return traces


def extract(work):
    src = json.loads((work / "sources.json").read_bytes())
    check(src["diagnostic"] == KERNEL and src["mem04"] == kernel.KERNEL, "kernels")
    check(
        src["probe"] == digest(HERE / "ack_probe.inc")
        and src["patch"] == digest(HERE / "ack_patch.py"),
        "instrumentation",
    )
    check((work / "eth06/qk_tcp/endpoint.c").read_text() == instrument(), "sender")
    lines = (work / "guest.log").read_text().splitlines()
    raw = map(json.loads, (work / "guest.jsonl").read_text().splitlines())
    cases = []
    for series, cfg, d, m4 in zip(
        parse(lines), plan(), raw, kernel.parse(lines), strict=True
    ):
        check(cfg == d["case"], "config")
        t, r = d["results"]
        check(m4["calls"] == t["syscalls"] + t["polls"], "calls")
        partial = m4["partial"]
        if t["firstbytes"] < REQUEST:
            check(
                partial
                and partial["call"] == 1
                and partial["copied"] == t["firstbytes"],
                "partial",
            )
            check(kernel.reason(partial) == "sndbuf", "reason")
            first = partial["before"]
            check(
                first["queued"] == next(v[6] for v in series if v[0] == "W"),
                "legacy marker",
            )
        loss = sum(
            p[k]
            for p in (t, r)
            for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
        )
        cases.append(
            {
                "case": cfg,
                "events": series,
                "link": d["link"],
                "nic_errors": loss,
                "unique_B": d["trace"]["unique_B"],
                "sender": {
                    k: t[k]
                    for k in (
                        "top",
                        "mss_start",
                        "mss_end",
                        "firstbytes",
                        "begin_snd",
                        "part_snd",
                        "part_queued",
                        "elapsed_ns",
                        "drain",
                        "cpu_ns",
                        "retrans",
                        "retrans_B",
                        "partial",
                        "polls",
                        "syscalls",
                    )
                },
                "receiver_ns": r["elapsed_ns"],
            }
        )
    return {
        "fields": ["tag", *RECORD],
        "cases": cases,
        "sources": src,
        "raw": {
            k: digest(work / k) for k in ("guest.log", "guest.jsonl", "sources.json")
        },
    }


def rows_of(case):
    return [dict(zip(("tag", *RECORD), row, strict=True)) for row in case["events"]]


def flushes(rows):
    """Side inputs at a possible drain. Do not copy a later guard or return value."""
    schedule = []
    for row in rows:
        if row["tag"] in ("J", "D"):
            schedule.append(
                (
                    row["tag"],
                    None
                    if not row["detail"]
                    else (row["una"], row["nxt"], row["max_window"]),
                )
            )
    return schedule


def dynamic(budget_B, schedule, rtx=2, after=3, *, fixed_goal=False, keep_charge=False):
    """Replay with a queue of unsent skb lengths. ACK timing and split counts are exogenous."""
    mss = 1448
    goal = 65160 // (2 * mss) * mss
    una = 0
    nxt = 10 * mss
    write = nxt + goal
    pending = [goal]
    index = 0
    splits = iter(after) if isinstance(after, tuple) else None
    count = 1
    early = bool(schedule and schedule[0][0] == "J")
    while write < REQUEST:
        charge = write - (0 if keep_charge else una) + (rtx + len(pending)) * 768
        if not early and charge >= budget_B:
            break
        if early or count == 16:
            if not early:
                count = 0
            kind = "J" if early else "D"
            early = False
            state = None
            if index < len(schedule):
                tag, state = schedule[index]
                check(kind == tag, "flush order")
                index += 1
            if state is not None:
                last = nxt
                una, nxt, window = state
                check(0 <= una <= last <= nxt <= write, "external ACK or credit")
                more = nxt - last
                while more:
                    check(pending, "overrun")
                    dose = min(pending[0], more)
                    more -= dose
                    pending[0] -= dose
                    if not pending[0]:
                        pending.pop(0)
                if not fixed_goal:
                    goal = window // (2 * mss) * mss
                rtx = min(
                    next(splits) if splits is not None else after,
                    (nxt - una + mss - 1) // mss,
                )
                if pending:
                    delta = min(REQUEST - write, max(0, goal - pending[-1]))
                    write += delta
                    pending[-1] += delta
                continue
        chunk = min(REQUEST - write, goal)
        pending.append(chunk)
        write += chunk
        count += 1
    return write


def audit(item):
    from itertools import product

    rows = rows_of(item)
    tag = "".join(e["tag"] for e in rows)
    cfg = item["case"]
    sender = item["sender"]
    check(not item["nic_errors"] and not item["link"]["dropped_frames"], "loss")
    check(sender["retrans"] == 0 and item["unique_B"] == 4 * REQUEST, "dose")
    check(sender["mss_start"] == sender["mss_end"] == 1448, "mss")
    check(
        tag.startswith("STG")
        and tag.endswith("O")
        and tag.count("L") == tag.count("U") == 1,
        "sequence",
    )
    l, u = tag.index("L"), tag.index("U")
    check(
        l < u and all(x["ns"] <= y["ns"] for x, y in itertools.pairwise(rows)), "clock"
    )
    inside, release, sample = rows[l], rows[u], rows[-1]
    check(
        inside["write"]
        == sender["firstbytes"]
        == inside["detail"]
        == release["detail"]
        == sample["write"],
        "inside syscall",
    )
    check(
        sample["sndbuf"] == sample["detail"] and sample["queued"] == sample["detail2"],
        "SO_MEMINFO race",
    )
    if inside["write"] < REQUEST:
        check(
            tag.count("W") == 1
            and tag.index("W") == l - 1
            and rows[l - 1]["detail"] == 1,
            "stop",
        )
        check(
            (sample["detail"], sample["detail2"])
            == (sender["part_snd"], sender["part_queued"]),
            "first external",
        )
    else:
        check("W" not in tag, "full")
    released = [0, 0, 0]
    advances = [0, 0, 0]
    growth = [0, 0, 0]
    draining = False
    for i, e in enumerate(rows):
        if e["tag"] == "F" or (e["tag"] == "I" and cfg["timing"] == "early_flush"):
            check(not draining, "nested backlog")
            draining = True
        if e["tag"] in ("J", "D"):
            check(draining, "backlog end")
            draining = False
        if e["tag"] == "A" and i < l:
            check(draining, "unexpected ACK under lock")
        if e["tag"] == "L":
            check(not draining, "missing backlog end")
        phase = 0 if i < l else (1 if i < u else 2)
        check(e["una"] <= e["nxt"] <= e["write"], "relative sequence")
        if e["tag"] == "T":
            check(
                e["detail2"] == 1448 and e["detail"] == e["max_window"] // 2896 * 1448,
                "goal",
            )
        if e["tag"] == "G":
            check(
                (e["queued"] >= e["sndbuf"]) == (tag[i + 1] == "W"),
                "admission predicate",
            )
            check(
                (e["detail"] == 16 and e["queued"] < e["sndbuf"])
                == (tag[i + 1] == "F"),
                "order",
            )
        if e["tag"] == "A":
            check(tag[i + 1] == "R" and e["detail"] == rows[i + 1]["una"], "ack pair")
            check(e["queued"] >= rows[i + 1]["queued"], "released")
            released[phase] += e["queued"] - rows[i + 1]["queued"]
            advances[phase] += rows[i + 1]["una"] - e["una"]
        if e["tag"] == "B":
            # Conditional on no TCP memory pressure and ordinary CUBIC.
            check(e["nospace"] and tag[i + 1] in "YE", "nospace")
            expand = not e["locked"] and e["flight"] < e["cwnd"]
            check(
                (tag[i + 1] == "Y") == expand and tag[i + 1 + int(expand)] == "E",
                "growth path",
            )
            target = e["sndbuf"]
            if expand:
                target = min(sender["top"], max(target, 4480 * max(10, e["cwnd"])))
            check(target == rows[i + 1 + int(expand)]["sndbuf"], "growth")
            growth[phase] += target - e["sndbuf"]
    check(
        tag.count("A") == tag.count("R") and tag.count("B") == tag.count("E"), "pairs"
    )
    budget_B = 44800 if cfg["arm"] == "auto" else int(cfg["arm"]) * 1024
    check(budget_B == sender["begin_snd"], "budget")
    check(
        sum(advances) == sample["una"] and budget_B + sum(growth) == sample["sndbuf"],
        "balance",
    )
    drain = flushes(rows)

    def outcomes(extreme):
        values = set()
        choices = [
            range(1, (state[1] - state[0] + 1447) // 1448 + 1)
            if extreme
            else range(2, 6)
            for _, state in drain
            if state
        ]
        for headers in product(range(2, 6), *choices):
            values.add(dynamic(budget_B, drain, headers[0], headers[1:]))
        return sorted(values)

    fixed = forecast(budget_B)["copied"]
    check(
        fixed == forecast(budget_B, 5)["copied"] == dynamic(budget_B, []),
        "no ack control",
    )
    observed = inside["write"]
    return {
        "arm": cfg["arm"],
        "timing": cfg["timing"],
        "first_B": observed,
        "forecast_B": fixed,
        "difference_B": observed - fixed,
        "drains": drain,
        "conditional_B": outcomes(False),
        "stress_B": outcomes(True),
        "unchanged_goal_B": dynamic(budget_B, drain, fixed_goal=True),
        "retain_acked_payload_B": dynamic(budget_B, drain, keep_charge=True),
        "ack_advance_B": advances,
        "released_B": released,
        "growth_B": growth,
        "sndbuf_B": [x["sndbuf"] for x in (inside, release, sample)],
        "queued_B": [x["queued"] for x in (inside, release, sample)],
        "ack_pairs": tag.count("R"),
        "space_checks": tag.count("B"),
        "expand_pass": tag.count("Y"),
        "goals_B": [x["detail"] for x in rows if x["tag"] == "T"],
    }


def report(data):
    check(
        data["fields"] == ["tag", *RECORD]
        and data["sources"]["diagnostic"] == KERNEL
        and data["sources"]["plan"] == EXPECT,
        "schema",
    )
    check([x["case"] for x in data["cases"]] == plan(), "matrix")
    cases = [audit(item) for item in data["cases"]]
    names = ["during", "release", "outside"]
    totals = {
        key: [sum(c[key][i] for c in cases) for i in range(3)]
        for key in ("ack_advance_B", "released_B", "growth_B")
    }
    first = [next((i for i, n in enumerate(c["ack_advance_B"]) if n), 3) for c in cases]
    return {
        "phases": names,
        "cases": cases,
        "total": totals,
        "first_advance": dict(
            zip([*names, "none"], [first.count(i) for i in range(4)], strict=True)
        ),
        "forecast_exact_native": sum(
            c["difference_B"] == 0 for c in cases if c["timing"] == "native"
        ),
        "phase_presence": {
            k: [sum(c[k][i] > 0 for c in cases) for i in range(3)] for k in totals
        },
        "forecast_exact": sum(c["difference_B"] == 0 for c in cases),
        "forecast_exact_standard_order": sum(
            c["difference_B"] == 0 for c in cases if c["timing"] != "early_flush"
        ),
        "conditional_unique_exact": sum(
            c["conditional_B"] == [c["first_B"]] for c in cases
        ),
        "stress_unique_exact": sum(c["stress_B"] == [c["first_B"]] for c in cases),
        "events": {
            k: sum(c[k] for c in cases)
            for k in ("ack_pairs", "space_checks", "expand_pass")
        },
        "unchanged_goal_exact": sum(
            c["unchanged_goal_B"] == c["first_B"] for c in cases
        ),
        "reserve_acked_exact": sum(
            c["retain_acked_payload_B"] == c["first_B"] for c in cases
        ),
    }
