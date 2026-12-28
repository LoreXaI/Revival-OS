# SPDX-License-Identifier: GPL-3.0-or-later
"""G8. FIFO pressure and deliberate losses on the isolated G2 bridge."""

import json
from hashlib import sha256
from unittest.mock import patch

from . import delivery as g2
from .bridge import FIELDS, SLOT
from .delivery import BLOCKS, HERE, QK, SIZE, check, digest

MSS = 1448
FULL = MSS * 45
EXTRA = ["reord_seen"]
ORDER = [
    "start",
    "o1",
    "o4",
    "o8",
    "late",
    "drop",
    "d24",
    "d17",
    "d16",
    "d12",
    "d8",
    "d4",
    "f24",
    "f32",
    "f40",
    "f41",
    "twin",
    "twin-flow",
    "tail",
    "twice",
    "mixed",
    "short-tail",
    "end",
]


ORDER_B = [
    "start",
    "pair10",
    "pair32",
    "pair64",
    "single64",
    "pair128",
    "pair256",
    "single256",
    "pair-short",
    "pair512",
    "pair1024",
    "single1024",
    "end",
]


def pulse(name):
    if name.startswith("pair"):
        count = 256 if name == "pair-short" else int(name[4:])
        return [*range(16), *range(31, 31 + count)]
    if name.startswith("single"):
        return list(range(16 + int(name[6:])))
    if name.startswith("twin"):
        return [*range(16), *range(31, 41)]
    if name.startswith("d") and name != "drop":
        return list(range(16))
    if name.startswith("f"):
        return list(range(int(name[1:])))
    return []


def case(src, name):
    return {
        "source": src,
        "scenario": name,
        "size": SIZE if name in ("short-tail", "pair-short") else FULL,
        "count": BLOCKS,
        "writes": 1,
        "rate": 4,
        "wire_mbps": 100,
        "mode": "native",
        "pause_ms": 0 if name == "twin-flow" else 450,
        "depth": int(name[1:]) if name.startswith("d") and name != "drop" else 8,
    }


def plan(second=False):
    order = ORDER_B if second else ORDER
    return [
        dict(case(src, name), pause_ms=0) if second else case(src, name)
        for src in (0, 1)
        for name in (order[::-1] if src else order)
    ]


def instrument():
    code = g2.instrument()
    check(code.count("size==65536") == 1 and code.count('    puts("");') == 1, "anchor")
    return code.replace("size==65536", "(size==65536 || size==65160)").replace(
        '    puts("");',
        """    uint32_t reord_seen;
    memcpy(&reord_seen,u.data+220,4);
    printf(" %u", reord_seen);
    puts("");""",
    )


def build(lab, work):
    src = instrument()
    with patch.object(g2, "instrument", return_value=src):
        g2.build(lab, work)
    path = work / "sources.json"
    sources = json.loads(path.read_bytes())
    sources.update(
        plan=digest(HERE / "PRESSURE.md"),
        delivery=digest(HERE / "delivery.py"),
        link=digest(QK / "eth06/qk_tcp/link.py"),
        sequence=digest(QK / "eth06/sequence.py"),
        acquisition=digest(HERE / "pressure.py"),
    )
    path.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")
    (work / "acquisition.py").write_bytes((HERE / "pressure.py").read_bytes())


def continuation(work):
    from shutil import copyfile

    dest = work / "b"
    dest.mkdir(mode=0o700)
    for x in ("disk/seed.dtb", "disk/disk.ext4", "disk/root/init"):
        (dest / x).parent.mkdir(exist_ok=True, parents=True)
        copyfile(work / x, dest / x)
    sources = json.loads((work / "sources.json").read_bytes())
    sources.update(
        plan=digest(HERE / "PRESSURE.md"), acquisition=digest(HERE / "pressure.py")
    )
    (dest / "sources.json").write_text(
        json.dumps(sources, indent=2, sort_keys=True) + "\n"
    )
    (dest / "acquisition.py").write_bytes((HERE / "pressure.py").read_bytes())
    return dest


def acquire(lab, work, second=False):
    from . import guest

    class Bridge(guest.Bridge):
        def __init__(self, c):
            name = c["scenario"]
            self.pulse = pulse(name)
            self.tail = {"tail": 1, "twice": 2, "mixed": 2, "short-tail": 2}.get(
                name, 0
            )
            if name in ("o1", "o4", "o8"):
                c = dict(c, scenario="short", overtake=int(name[1:]))
            if name == "mixed":
                c = dict(c, scenario="drop")
            if self.pulse:
                c = dict(c, scenario="shared")
            super().__init__(c)

        def schedule(self, now, side, frame, queue):
            reached = self.reached
            result = super().schedule(now, side, frame, queue)
            if self.pulse and not reached and self.reached:
                check(self.cross_served == 1 and not self.cross_drop, "first cross")
                start = self.rows[-1]["wire_ns"] + self.origin
                self.cross = [start + j * SLOT for j in self.pulse[1:]]
            if self.tail and result and result[1]:
                r = result[1]
                if r["B"] and r["edge"] + r["B"] == 4 * self.period:
                    self.tail -= 1
                    self.drop += 1
                    return None
            return result

    # Unlike G2, the second direction runs the order in reverse.
    import asyncio
    from contextlib import redirect_stderr, redirect_stdout

    run = guest.run
    sources = json.loads((work / "sources.json").read_bytes())
    for name in ("disk/seed.dtb", "disk/disk.ext4", "disk/root/init"):
        check(digest(work / name) == sources[name], "fixture")
    for key in ("qemu", "system_arm", "kernel", "kconfig", "dtb"):
        check(digest(lab / guest.inputs.LAB[key]) == sources[key], "input")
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
            FIELDS=run.FIELDS + g2.EXTRA + EXTRA,
        ),
    ):
        asyncio.run(run.run(lab, work / "disk", plan(second)))


EVENTS = [k for k in FIELDS if k != "ts"]


def extract(work):
    """Retain writes 4 and 5, including any segment that straddles the end."""
    witness = {"schema": "sim07c-pressure-witness-v1", "fields": EVENTS, "series": []}
    for second, folder in enumerate((work, work / "b")):
        path = folder / "guest.jsonl"
        pins = json.loads((folder / "sources.json").read_bytes())
        check(
            sha256(instrument().encode()).hexdigest()
            == pins["eth06/qk_tcp/endpoint.c"],
            "source",
        )
        check(digest(folder / "acquisition.py") == pins["acquisition"], "acquisition")
        g = {"origin": digest(path), "sources": pins, "cases": []}
        for line, expected in zip(
            path.read_bytes().splitlines(), plan(second), strict=True
        ):
            raw = json.loads(line)
            c, link, trace = raw["case"], raw["link"], raw["trace"]
            check(c == expected, "case")
            tx, rx = raw["results"][:: 1 - 2 * c["source"]]
            rows = link["rows"]
            check(
                tx["mss_start"] == tx["mss_end"] == MSS
                and trace["unique_B"] == BLOCKS * c["size"]
                and trace["data_frames"] == tx["data_segs_out"],
                "dose",
            )
            check(
                sum(r["out_ns"] is None for r in rows) == link["dropped_frames"],
                "incomplete",
            )
            lo = 3 * c["size"]
            hi = max(
                r["edge"] + r["B"] for r in rows if lo <= r["edge"] < 5 * c["size"]
            )
            end = next(r["in_ns"] for r in rows if not r["B"] and r["edge"] >= hi)
            subset = [
                r
                for r in rows
                if (
                    lo <= r["edge"] < hi
                    if r["B"]
                    else lo <= r["edge"] and r["in_ns"] <= end
                )
            ]
            check(
                sum(r["B"] for r in subset) == hi - lo + tx["retrans_B"],
                "exterior event",
            )
            g["cases"].append(
                {
                    "case": c,
                    "rows": [[r.get(k) for k in EVENTS] for r in subset],
                    "drops": link["dropped_frames"],
                    "cross_served": link["cross_served"],
                    "cross_drop": link["cross_drop"],
                    "late_ns": link["max_release_late_ns"],
                    "retx": tx["retrans"],
                    "repeated_B": tx["retrans_B"],
                    "ooo": rx["ooo"],
                    "reord_seen": tx["reord_seen"],
                    "dsack": tx["dsack_dups"],
                    "dsack_packets": trace["dsack_packets"],
                    "probes": tx["global_loss_probes"],
                    "rto": tx["rto_count"],
                    "rx_rto": rx["rto_count"],
                    "errors": [
                        [
                            x[k]
                            for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")
                        ]
                        for x in (tx, rx)
                    ],
                    "ends": [rx[f"end_ns{i}"] for i in range(BLOCKS)],
                    "first4": rx["first_ns3"],
                }
            )
        witness["series"].append(g)
    return witness


def replay(c, data):
    """Reconstruct service in remaining ns, with cross-traffic first at ties."""
    offsets = pulse(c["scenario"])
    hit = next(p["wire_ns"] for p in data if p["edge"] == 3 * c["size"] + 4 * MSS)
    events = [(hit + j * SLOT, 0, j, SLOT) for j in offsets]
    events.extend((p["wire_ns"], 1, i, (p["B"] + 90) * 80) for i, p in enumerate(data))
    backlog = last = peak = 0
    lost = [[], []]
    for now, lane, i, cost in sorted(events):
        backlog = max(0, backlog - (now - last))
        last = now
        if backlog + cost > c["depth"] * SLOT:
            lost[lane].append(i)
        else:
            if lane:
                peak = max(peak, backlog)
                check(data[i]["service_ns"] == now + backlog + cost, "FIFO clock")
            backlog += cost
    return lost[0], lost[1], peak


def reduce_case(x):
    from itertools import pairwise

    from qk01.eth06.sequence import _insert

    c = x["case"]
    name = c["scenario"]
    lo, edge = 3 * c["size"], 4 * c["size"]
    frames = [dict(zip(EVENTS, r, strict=True)) for r in x["rows"]]
    data = [p for p in frames if p["B"]]
    acks = [p for p in frames if not p["B"]]
    check(data and acks, "missing trace")
    check(all(a["in_ns"] <= b["in_ns"] for a, b in pairwise(frames)), "time order")
    check(
        all(p["out_ns"] is not None and p["in_ns"] <= p["out_ns"] for p in acks), "ACK"
    )
    check(all(a["wire_ns"] < b["wire_ns"] for a, b in pairwise(data)), "ingress order")
    sent = []
    copies = []
    attempts = []
    for i, p in enumerate(data):
        at, n = p["edge"], p["B"]
        check(0 < n <= MSS and p["in_ns"] <= p["wire_ns"], "ingress")
        duplicate = _insert(sent, at, at + n)
        check(duplicate in (0, n), "partial")
        p["copy"] = bool(duplicate)
        if duplicate:
            copies.append(p)
        if p["out_ns"] is None:
            attempts.append(i)
        else:
            check(
                p["service_ns"] is not None
                and p["out_ns"] >= p["service_ns"] >= p["wire_ns"],
                "egress",
            )
    hi = max(p["edge"] + p["B"] for p in data)
    check(
        5 * c["size"] <= hi < 5 * c["size"] + MSS
        and sent == [(lo, hi)]
        and acks[-1]["edge"] >= hi,
        "coverage",
    )
    check(
        x["retx"] == len(copies) and x["repeated_B"] == sum(p["B"] for p in copies),
        "copies",
    )
    check(len(attempts) == x["drops"], "missing")
    traffic = pulse(name)
    peak = None
    if traffic:
        foreign, ours, peak = replay(c, data)
        check(
            ours == attempts
            and len(foreign) == x["cross_drop"]
            and len(traffic) == x["cross_served"] + len(foreign),
            "FIFO",
        )
    else:
        check(not x["cross_drop"] and not x["cross_served"], "foreign")
        imposed = []
        if name in ("drop", "mixed"):
            imposed.append(lo + 4 * MSS)
        if name in ("tail", "twice", "mixed", "short-tail"):
            imposed.extend(
                [edge - (376 if c["size"] == SIZE else MSS)]
                * (1 if name == "tail" else 2)
            )
        check(
            sorted(imposed) == sorted(data[i]["edge"] for i in attempts),
            "explicit drops",
        )
    arrived = sorted(
        (p for p in data if p["out_ns"] is not None), key=lambda p: p["out_ns"]
    )
    delivered = []
    first_gap = fill = None
    duplicates = 0
    for p in arrived:
        frontier = delivered[0][1] if delivered and delivered[0][0] == lo else lo
        if p["edge"] > frontier and first_gap is None:
            first_gap = frontier
        if p["edge"] == first_gap and fill is None:
            fill = "copy" if p["copy"] else "original"
        duplicates += _insert(delivered, p["edge"], p["edge"] + p["B"])
    check(delivered == sent, "delivery")
    lost_replicas = sum(p["out_ns"] is None for p in copies)
    missed = x["drops"] - lost_replicas
    check(
        duplicates == x["repeated_B"] - sum(data[i]["B"] for i in attempts),
        "byte balance",
    )
    ends = x["ends"]
    intervals = [v - u for u, v in pairwise([0] + ends)]
    check(
        len(intervals) == BLOCKS
        and min(intervals) >= 0
        and ends[2] <= x["first4"] <= ends[3],
        "reader",
    )
    check(len(x["errors"]) == 2 and all(len(r) == 4 for r in x["errors"]), "devices")
    clean = not any(any(r) for r in x["errors"]) and not x["rx_rto"]
    deficit = MSS * len(copies) - x["repeated_B"]
    joint = bool(
        clean
        and copies
        and not deficit
        and x["rto"] == 1
        and x["ooo"] > 0
        and not x["reord_seen"]
        and not x["dsack"]
        and not x["dsack_packets"]
    )
    expected = (
        max(0, len(traffic) + 1 - c["depth"])
        if traffic == list(range(len(traffic))) and traffic
        else None
    )
    return {
        **{
            k: x[k]
            for k in (
                "retx",
                "drops",
                "ooo",
                "dsack",
                "reord_seen",
                "rto",
                "probes",
                "repeated_B",
                "late_ns",
            )
        },
        "source": c["source"],
        "scenario": name,
        "clean": clean,
        "deficit_B": deficit,
        "queue_delay_ns": peak,
        "segment_at_boundary_B": next(
            p["B"] for p in data if p["edge"] < edge <= p["edge"] + p["B"]
        ),
        "bytes_into_next": next(
            p["edge"] + p["B"] - edge
            for p in data
            if p["edge"] < edge <= p["edge"] + p["B"]
        ),
        "sack_acks": sum(bool(a["sack"]) for a in acks),
        "continuous_prediction": expected,
        "lost_first": missed,
        "lost_copies": lost_replicas,
        "delivered_duplicate_B": duplicates,
        "first_gap_B": first_gap,
        "first_fill": fill,
        "replicas_after_write4": sum(p["edge"] >= edge for p in copies),
        "first_ack4_ns": next(p["in_ns"] for p in acks if p["edge"] >= edge)
        - data[0]["in_ns"],
        "gap34_ns": intervals[3],
        "inside4_ns": ends[3] - x["first4"],
        "gap45_ns": intervals[4],
        "max_gap_ns": max(intervals),
        "max_at": intervals.index(max(intervals)) + 1,
        "joint": joint,
        "exact_counts": joint and x["retx"] == 526 and x["ooo"] == 35,
    }


def report(data):
    check(
        data["schema"] == "sim07c-pressure-witness-v1" and data["fields"] == EVENTS,
        "schema",
    )
    check(len(data["series"]) == 2, "series")
    groups = []
    for second, g in enumerate(data["series"]):
        check([x["case"] for x in g["cases"]] == plan(second), "order")
        rows = [reduce_case(x) for x in g["cases"]]
        groups.append(
            {
                "origin": g["origin"],
                "rows": rows,
                "blocks": BLOCKS * len(rows),
                "clean": sum(r["clean"] for r in rows),
                "joint": sum(r["joint"] for r in rows),
                "exact": sum(r["exact_counts"] for r in rows),
                "pauses_ge500ms": sum(r["max_gap_ns"] >= 500000000 for r in rows),
            }
        )
    return {
        "schema": "sim07c-pressure-v1",
        "guest": True,
        "fit_allowed": False,
        "series": groups,
    }
