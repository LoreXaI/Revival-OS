# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-07C G6. Native receiver credit, write boundaries and negotiated MSS."""

import json
from hashlib import sha256
from types import FunctionType
from unittest.mock import patch

from . import credit, delivery
from .delivery import BLOCKS, HERE, QK, SIZE, check, digest

MSS = (1448, 1200, 1024)
BUFFERS = ("12", "16", "24", "wide")
MODES = ("ready", "wait", "hold")
ORDER = [f"{b}-{m}-{state}" for m in MSS for b in BUFFERS for state in MODES]
LINK = "05830d575516edf23e6fbd94092e89d8b1dbccde1b9c174ca8f8ced847ddee5a"


def plan():
    return [
        {
            "source": src,
            "size": SIZE,
            "writes": 1,
            "count": BLOCKS,
            "rate": 4,
            "wire_mbps": 100,
            "pause_ms": 100 if name.endswith("hold") else 0,
            "mode": "hold" if name.endswith("hold") else "native",
            "scenario": name,
            "mss": int(name.split("-")[1]),
        }
        for src in (0, 1)
        for name in ORDER
    ]


def instrument():
    src = credit.instrument(ORDER)
    values = ",".join(str(c["mss"] + 12) for c in plan()[: len(ORDER)])
    pauses = ",".join(str(c["pause_ms"]) for c in plan()[: len(ORDER)])
    edits = [
        (" && !pause_ms);", ");"),
        (
            "    int rcvbuf=0;",
            f"""    static const int maxseg[]={{{values}}};
    static const unsigned pauses[]={{{pauses}}};
    CHECK(pause_ms==pauses[idx]);
    int rcvbuf=0;""",
        ),
        (
            "        CHECK(!setsockopt(fd,SOL_SOCKET,SO_RCVBUF",
            """        CHECK(!setsockopt(fd,IPPROTO_TCP,TCP_MAXSEG,&maxseg[idx],sizeof(int)));
        CHECK(!setsockopt(fd,SOL_SOCKET,SO_RCVBUF""",
        ),
    ]
    for old, new in edits:
        check(src.count(old) == 1, "anchor")
        src = src.replace(old, new)
    return src


def build(lab, work):
    src = instrument()
    with patch.object(credit, "instrument", return_value=src):
        credit.build(lab, work, ORDER)
    path = work / "sources.json"
    sources = json.loads(path.read_bytes())
    check(digest(QK / "eth06/qk_tcp/link.py") == LINK, "QK link changed")
    sources.update(
        plan=digest(HERE / "MSS.md"), credit=digest(HERE / "credit.py"), link=LINK
    )
    path.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")


def summaries(original):
    """Specialize only the single literal MSS in the pinned QK-TCP summary."""
    code = original.__code__
    check(code.co_consts.count(1448) == 1, "MSS guard missing")
    table = {}
    for mss in MSS:
        constants = tuple(mss if k == 1448 else k for k in code.co_consts)
        table[mss] = FunctionType(
            code.replace(co_consts=constants), original.__globals__
        )

    def summarize(case, frames, results):
        return table[case["mss"]](case, frames, results)

    return summarize


def acquire(lab, work):
    from . import guest

    check(digest(QK / "eth06/qk_tcp/link.py") == LINK, "QK link changed")
    run = guest.run
    original = delivery.acquire

    # credit.acquire installs its window observer and G2 timing fields first.
    # Substitute this plan at the last handoff so the hold cases retain their pause.
    def start(lab, work):
        with patch.object(guest, "plan", plan):
            original(lab, work)

    with (
        patch.object(delivery, "acquire", start),
        patch.object(run, "summary", summaries(run.summary)),
    ):
        credit.acquire(lab, work, ORDER)


def extract(work):
    path = work / "guest.jsonl"
    sources = json.loads((work / "sources.json").read_bytes())
    check(
        sha256(instrument().encode()).hexdigest() == sources["eth06/qk_tcp/endpoint.c"],
        "source",
    )
    cases = []
    for line, expected in zip(path.read_bytes().splitlines(), plan(), strict=True):
        raw = json.loads(line)
        check(raw["case"] == expected, "plan")
        src = expected["source"]
        mss = expected["mss"]
        trace, link, results = raw["trace"], raw["link"], raw["results"]
        tx, rx = results[src], results[1 - src]
        check(
            trace["advertised_mss"] == mss + 12
            and tx["mss_start"]
            == tx["mss_end"]
            == max(map(int, trace["payload_hist"]))
            == mss,
            "MSS",
        )
        check(
            not link["dropped_frames"]
            and not link["cross_served"]
            and not link["cross_drop"],
            "bridge",
        )
        check(
            trace["unique_B"] == credit.TOTAL
            and tx["retrans"] == len(trace["overlap_sample"])
            and tx["retrans_B"]
            == sum(s["repeated_B"] for s in trace["overlap_sample"]),
            "dose",
        )
        check(
            not any(tx[k] for k in delivery.EXTRA[1:] + credit.EXTRA)
            and rx["end_ns11"] <= rx["elapsed_ns"],
            "reader",
        )
        rows = link["rows"]
        acks = [r for r in rows if r.get("flags") == 16 and r["edge"] <= credit.TOTAL]
        copies = []
        for s in trace["overlap_sample"]:
            packets = [r for r in rows if r["B"] and r["edge"] == s["seq"]]
            check(
                len(packets) == 2 and all(r["B"] == s["repeated_B"] for r in packets),
                "non-identical overlap",
            )
            dsack = next(
                (
                    r["in_ns"]
                    for r in acks
                    if r["edge"] >= s["end"]
                    and r["sack"]
                    and r["sack"][0] == [s["seq"], s["end"]]
                ),
                None,
            )
            copies.append(
                [
                    s["seq"],
                    s["end"],
                    packets[0]["in_ns"],
                    packets[1]["in_ns"],
                    packets[1]["out_ns"],
                    dsack,
                ]
            )
        check(
            link["held_from_B"] == (4 * SIZE if expected["mode"] == "hold" else None),
            "hold",
        )
        pending = []
        if link["held_from_B"]:
            j = next(i for i, r in enumerate(acks) if r["edge"] == 4 * SIZE)
            prev = acks[j - 1]["edge"]
            pending = sorted(
                {
                    (r["edge"], r["B"])
                    for r in rows
                    if r["B"]
                    and prev <= r["edge"] < 4 * SIZE
                    and r["in_ns"] < acks[j]["in_ns"]
                }
            )
        cases.append(
            {
                "source": src,
                "scenario": expected["scenario"],
                "syn": link["syn"],
                "mss": mss,
                "advertised": trace["advertised_mss"],
                "payload_hist": trace["payload_hist"],
                "acks": [[r["in_ns"], r["out_ns"], r["edge"], r["win"]] for r in acks],
                "pending": [list(pair) for pair in pending],
                "copies": copies,
                "dsack": tx["dsack_dups"],
                "ooo": rx["ooo"],
                "probes": tx["global_loss_probes"],
                "late_ns": link["max_release_late_ns"],
                "rto": [r["rto_count"] for r in results],
                "rx_errors": [
                    [r[k] for k in ("rx_dropped", "rx_errors", "rx_missed", "rx_fifo")]
                    for r in results
                ],
                "rcvbuf": rx["rcvbuf"],
                "slept_ns": rx["slept_ns"],
                "first_ns": rx["first_ns0"],
                "ends": [rx[f"end_ns{i}"] for i in range(BLOCKS)],
            }
        )
    return {
        "schema": "sim07c-mss-witness-v1",
        "origin": digest(path),
        "sources": sources,
        "ack_fields": ["in_ns", "out_ns", "edge_B", "window_raw"],
        "copy_fields": [
            "begin_B",
            "end_B",
            "original_ns",
            "repeat_ns",
            "sent_ns",
            "dsack_ns",
        ],
        "pending_fields": ["begin_B", "length_B"],
        "cases": cases,
    }


def assess(c):
    row = credit.assess(c)
    buf, mss, mode = c["scenario"].split("-")
    mss = int(mss)
    check(
        c["advertised"] == mss + 12
        and c["mss"] == mss == max(map(int, c["payload_hist"])),
        "MSS",
    )
    check(
        sum(int(n) * count for n, count in c["payload_hist"].items())
        == credit.TOTAL + sum(e["length_B"] for e in row["copies"]),
        "byte accounting",
    )
    tail = SIZE % mss or mss
    row.update(mss=mss, mode=mode, buffer=buf, tail_B=tail)
    held = None
    if mode == "hold":
        j = next(i for i, r in enumerate(c["acks"]) if r[2] == 4 * SIZE)
        held = c["acks"][j]
        check(j > 0 and held[1] - held[0] >= 60000000 and c["pending"], "held ACK")
        pos = c["acks"][j - 1][2]
        row.update(
            hold_ns=held[1] - held[0],
            pending_segments=len(c["pending"]),
            pending_B=4 * SIZE - pos,
        )
        for start, count in c["pending"]:
            check(start == pos and 0 < count <= mss, "data before hold")
            pos += count
        check(pos == 4 * SIZE, "incomplete data before hold")
    else:
        check(not c["pending"], "unexpected hold")
    for e, copy in zip(row["copies"], c["copies"], strict=True):
        e.update(
            at_fourth=e["end_B"] == 4 * SIZE,
            aligned_tail=e["end_B"] == 4 * SIZE and e["length_B"] == tail,
            during_hold=bool(held and held[0] < copy[3] < held[1]),
        )
    return row


def summarize(rows):
    events = [e for r in rows for e in r["copies"]]
    return {
        "cases": len(rows),
        "retx_cases": sum(bool(r["retx"]) for r in rows),
        "zero_cases": sum(bool(r["zero_acks"]) for r in rows),
        "retx": len(events),
        "at_right_edge": sum(e["right_edge"] for e in events),
        "at_write_edge": sum(e["write_edge"] for e in events),
        "at_fourth": sum(e["at_fourth"] for e in events),
        "aligned_tail": sum(e["aligned_tail"] for e in events),
        "during_hold": sum(e["during_hold"] for e in events),
        "full": sum(e["length_B"] == r["mss"] for r in rows for e in r["copies"]),
        "before_zero": sum(e["before_zero"] for e in events),
        "dsack_after": sum(e["dsack_after"] for e in events),
    }


def report(data):
    check(data["schema"] == "sim07c-mss-witness-v1", "schema")
    rows = []
    for c, expected in zip(data["cases"], plan(), strict=True):
        check(
            (c["source"], c["scenario"]) == (expected["source"], expected["scenario"]),
            "order",
        )
        rows.append(assess(c))
    series = []
    for src in (0, 1):
        for mss in MSS:
            group = [
                r
                for r in rows
                if r["source"] == src
                and r["mss"] == mss
                and r["mode"] == "wait"
                and r["buffer"] != "wide"
            ]
            zeros = [r["zero_at_B"] for r in group]
            copies = [r["copies"][0]["end_B"] if r["copies"] else None for r in group]
            series.append(
                {
                    "source": src,
                    "mss": mss,
                    "first_zero_B": zeros,
                    "first_copy_B": copies,
                    "zero_increasing": None
                    if None in zeros
                    else zeros[0] < zeros[1] < zeros[2],
                    "copy_increasing": None
                    if None in copies
                    else copies[0] < copies[1] < copies[2],
                }
            )
    return {
        "schema": "sim07c-mss-v1",
        "origin": data["origin"],
        "guest": True,
        "fit_allowed": False,
        "clean": sum(r["clean"] for r in rows),
        "blocks": BLOCKS * len(rows),
        "pauses_ge500ms": sum(r["pauses_ge500ms"] for r in rows),
        "by_mode": {
            mode: summarize([r for r in rows if r["mode"] == mode]) for mode in MODES
        },
        "triplets": series,
        "hold_one": summarize([r for r in rows if r.get("pending_segments") == 1]),
        "hold_multiple": summarize(
            [r for r in rows if r.get("pending_segments", 0) > 1]
        ),
        "rows": rows,
    }
