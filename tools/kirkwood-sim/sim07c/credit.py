# SPDX-License-Identifier: GPL-3.0-or-later
"""G4 and G5. Receiver credit on the isolated G2 link. No acquisition on import."""

import itertools
import json
import struct
from hashlib import sha256
from unittest.mock import patch

from . import delivery as g2
from .delivery import BLOCKS, HERE, SIZE, check, digest

MATRIX = ["wide-ready", "wide-wait", "small-wait", "small-ready"]
ORDER = MATRIX + MATRIX[::-1]
MATRIX5 = ["12-wait", "16-wait", "24-wait"]
ORDER5 = MATRIX5 + MATRIX5[::-1]
EXTRA = ["rcvbuf", "slept_ns"]
TOTAL = SIZE * BLOCKS


def requested(s):
    name = s.split("-")[0]
    if name == "small":
        return 16384
    if name == "wide":
        return 1048576
    return int(name) * 1024


def instrument(order=ORDER):
    src = g2.instrument()
    sizes = ",".join(str(requested(s)) for s in order)
    delays = ",".join("1" if s.endswith("wait") else "0" for s in order)
    edits = [
        (
            "    if (!tx) {\n        struct sockaddr_in local",
            f"""    static const int sizes[]={{{sizes}}}, waits[]={{{delays}}};
    CHECK(port>=10001 && port<10001+{2 * len(order)} && !pause_ms);
    unsigned idx=(port-10001)%{len(order)};
    int rcvbuf=0;
    uint64_t slept=0;
    if (!tx) {{
        CHECK(!setsockopt(fd,SOL_SOCKET,SO_RCVBUF,&sizes[idx],sizeof(int)));
        struct sockaddr_in local""",
        ),
        (
            "        close(srv);",
            """        close(srv);
        socklen_t sl=sizeof rcvbuf;
        CHECK(!getsockopt(fd,SOL_SOCKET,SO_RCVBUF,&rcvbuf,&sl) && sl==sizeof rcvbuf);""",
        ),
        (
            "        memcpy(expected,&i,sizeof i);",
            """        if (!tx && i==3 && waits[idx]) {
            uint64_t before_sleep=ns();
            struct timespec delay={.tv_nsec=150000000};
            CHECK(!clock_nanosleep(CLOCK_MONOTONIC,0,&delay,NULL));
            slept=ns()-before_sleep;
        }
        memcpy(expected,&i,sizeof i);""",
        ),
        (
            '    puts("");',
            """    printf(" %d %llu",rcvbuf,(unsigned long long)slept);
    puts("");""",
        ),
    ]
    for old, new in edits:
        check(src.count(old) == 1, "anchor")
        src = src.replace(old, new)
    return src


def build(lab, work, order=ORDER):
    src = instrument(order)
    with patch.object(g2, "instrument", return_value=src):
        g2.build(lab, work)
    path = work / "sources.json"
    sources = json.loads(path.read_bytes())
    sources.update(
        plan=digest(HERE / "CREDIT.md"), delivery=digest(HERE / "delivery.py")
    )
    path.write_text(json.dumps(sources, indent=2, sort_keys=True) + "\n")


def scale(options):
    value = None
    while options and options[0]:
        kind = options[0]
        if kind == 1:
            options = options[1:]
            continue
        check(len(options) >= 2 and 2 <= options[1] <= len(options), "option length")
        if kind == 3:
            check(options[1] == 3 and value is None and options[2] <= 14, "shift")
            value = options[2]
        options = options[options[1] :]
    return value


def acquire(lab, work, order=ORDER):
    from . import guest

    class WindowBridge(guest.Bridge):
        def __init__(self, case):
            super().__init__(case)
            self.syn = {}

        def schedule(self, now, side, frame, queue):
            result = super().schedule(now, side, frame, queue)
            if frame[12:14] == b"\x08\x00" and frame[23] == 6:
                off = 14 + (frame[14] & 15) * 4
                h, flags, win = struct.unpack_from("!BBH", frame, off + 12)
                if flags & 2:
                    self.syn[side] = [win, scale(frame[off + 20 : off + (h >> 4) * 4])]
                if result and result[1] and side != self.case["source"]:
                    result[1].update(win=win, flags=flags)
            return result

        def metrics(self):
            return dict(**super().metrics(), syn=[self.syn[0], self.syn[1]])

    template = guest.plan()[0]
    plan = [
        dict(template, source=src, scenario=s, pause_ms=0)
        for src in (0, 1)
        for s in order
    ]
    with (
        patch.multiple(guest, Bridge=WindowBridge, plan=lambda: plan),
        patch.multiple(g2, SCENARIOS=order, EXTRA=g2.EXTRA + EXTRA),
    ):
        g2.acquire(lab, work)


def extract(work, order=ORDER):
    path = work / "guest.jsonl"
    sources = json.loads((work / "sources.json").read_bytes())
    check(
        sha256(instrument(order).encode()).hexdigest()
        == sources["eth06/qk_tcp/endpoint.c"],
        "source",
    )
    cases = []
    for line in path.read_bytes().splitlines():
        raw = json.loads(line)
        c, results, link, trace = (raw[k] for k in ("case", "results", "link", "trace"))
        src = c["source"]
        tx, rx = results[src], results[1 - src]
        check(
            c["size"] == SIZE
            and c["count"] == BLOCKS
            and c["writes"] == 1
            and c["rate"] == 4
            and c["wire_mbps"] == 100
            and c["pause_ms"] == 0
            and c["mode"] == "native"
            and not link["dropped_frames"]
            and not link["cross_served"]
            and not link["cross_drop"],
            "geometry",
        )
        check(
            trace["unique_B"] == TOTAL
            and tx["mss_start"] == tx["mss_end"] == 1448
            and tx["retrans"] == len(trace["overlap_sample"])
            and tx["retrans_B"]
            == sum(s["repeated_B"] for s in trace["overlap_sample"]),
            "dose",
        )
        check(
            not any(tx[k] for k in g2.EXTRA[1:] + EXTRA)
            and rx["end_ns11"] <= rx["elapsed_ns"],
            "reader",
        )
        rows = link["rows"]
        acks = [
            r for r in rows if "win" in r and r["flags"] == 16 and r["edge"] <= TOTAL
        ]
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
        cases.append(
            {
                "source": src,
                "scenario": c["scenario"],
                "syn": link["syn"],
                "acks": [[r["in_ns"], r["out_ns"], r["edge"], r["win"]] for r in acks],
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
        "schema": "sim07c-credit-witness-v1",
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
        "cases": cases,
    }


def assess(c):
    src = c["source"]
    shift = c["syn"][1 - src][1] if all(a[1] is not None for a in c["syn"]) else 0
    check(0 <= shift <= 14, "scale")
    acks = c["acks"]
    check(
        all(0 <= a <= b and 0 <= e <= TOTAL and 0 <= w <= 65535 for a, b, e, w in acks)
        and all(x[0] <= y[0] and x[1] <= y[1] for x, y in itertools.pairwise(acks)),
        "ack order",
    )
    section = [a for a in acks if 3 * SIZE <= a[2] < TOTAL]
    check(section, "no ACK after third boundary")
    zero = [a for a in section if not a[3]]
    first = zero[0] if zero else None
    opened = next((a for a in acks if first and a[0] > first[0] and a[3]), None)
    events = []
    for start, end, orig, copy, sent, dsack in c["copies"]:
        check(0 <= start < end <= TOTAL and orig < copy <= sent, "repeat")
        prior = [a for a in acks if a[1] < copy]
        check(prior, "missing credit")
        _, _, edge, raw = prior[-1]
        window = raw << shift
        events.append(
            {
                "end_B": end,
                "length_B": end - start,
                "ack_B": edge,
                "window_B": window,
                "right_edge": end == edge + window,
                "write_edge": end % SIZE == 0,
                "same_credit_before_original": prior[-1][1] < orig,
                "intervening_acks": sum(orig < a[0] < copy for a in acks),
                "before_zero": bool(first and copy < first[0]),
                "dsack_after": dsack is not None and sent < dsack,
                "repeat_after_ns": copy - orig,
            }
        )
    ends = c["ends"]
    check(len(ends) == BLOCKS and 0 <= c["first_ns"] <= ends[0], "reader")
    gaps = [t - u for t, u in zip(ends, [0] + ends[:-1])]
    slept = c["slept_ns"]
    check(
        min(gaps) >= 0
        and 0 <= slept <= gaps[3]
        and (slept > 0) == c["scenario"].endswith("wait"),
        "reader pause",
    )
    check(
        len(c["rto"]) == len(c["rx_errors"]) == 2
        and all(len(r) == 4 for r in c["rx_errors"]),
        "counters",
    )
    return {
        "source": src,
        "scenario": c["scenario"],
        "rcvbuf": c["rcvbuf"],
        "shift": shift,
        "clean": not any(c["rto"]) and not any(any(r) for r in c["rx_errors"]),
        "min_window_B": min(a[3] for a in section) << shift,
        "zero_acks": len(zero),
        "zero_at_B": first[2] if first else None,
        "reopen_ns": opened[0] - first[0] if opened else None,
        "reopen_B": opened[3] << shift if opened else None,
        "retx": len(events),
        "copies": events,
        "probes": c["probes"],
        "dsack": c["dsack"],
        "ooo": c["ooo"],
        "first_ns": c["first_ns"],
        "first_complete_ns": ends[0],
        "last_ns": ends[-1],
        "gap34_ns": gaps[3],
        "slept_ns": slept,
        "residual_ns": gaps[3] - slept,
        "max_gap_ns": max(gaps),
        "max_at_block": gaps.index(max(gaps)) + 1,
        "pauses_ge500ms": sum(g >= 500000000 for g in gaps),
    }


def report(data):
    return _report(data, ORDER)


def report5(data):
    result = _report(data, ORDER5)
    result["schema"] = "sim07c-credit5-v1"
    result["triplets"] = []
    for i in range(0, len(result["rows"]), 3):
        group = sorted(
            result["rows"][i : i + 3], key=lambda r: requested(r["scenario"])
        )
        zeros = [r["zero_at_B"] for r in group]
        copies = [r["copies"][0]["end_B"] if r["copies"] else None for r in group]
        result["triplets"].append(
            {
                "source": group[0]["source"],
                "pass": 1 + (i // 3) % 2,
                "first_copy_B": copies,
                "first_zero_B": zeros,
                "copy_increasing": None
                if None in copies
                else copies[0] < copies[1] < copies[2],
                "zero_increasing": None
                if None in zeros
                else zeros[0] < zeros[1] < zeros[2],
            }
        )
    return result


def _report(data, order):
    check(data["schema"] == "sim07c-credit-witness-v1", "schema")
    cases = data["cases"]
    check(
        [(c["source"], c["scenario"]) for c in cases]
        == [(i, s) for i in (0, 1) for s in order],
        "order",
    )
    rows = [assess(c) for c in cases]
    events = [e for r in rows for e in r["copies"]]
    return {
        "schema": "sim07c-credit-v1",
        "origin": data["origin"],
        "guest": True,
        "fit_allowed": False,
        "clean": sum(r["clean"] for r in rows),
        "blocks": BLOCKS * len(rows),
        "zero_cases": sum(bool(r["zero_acks"]) for r in rows),
        "pauses_ge500ms": sum(r["pauses_ge500ms"] for r in rows),
        "retx": len(events),
        "at_right_edge": sum(e["right_edge"] for e in events),
        "at_write_edge": sum(e["write_edge"] for e in events),
        "before_zero": sum(e["before_zero"] for e in events),
        "dsack_after": sum(e["dsack_after"] for e in events),
        "rows": rows,
    }
