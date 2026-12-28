# SPDX-License-Identifier: GPL-3.0-or-later
"""G11. QK-W runs around the 16-segment half-window boundary."""

import json
from hashlib import sha256
from pathlib import Path
from types import FunctionType
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
FILTER = "4111f24d9ce71909699f3e6c687d74e82638773e57341b9b3aa82afba37f7904"
PROBE = "c94e50012f69bb4fbb82b87b7bbb8dee5f0b6006175c03604e2487e21c34a0c2"
MATRIX = [
    (m, w)
    for m in (1448, 1200, 1024)
    for w in dict.fromkeys((32 * m - 128, 32 * m, 32 * m + 128, 46336))
]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def acquire(index, work):
    """Single fresh interpreter in qk01, existing restricted usernet fixture."""
    import os
    import signal

    from eth06.qk_tcp import window_limit as base

    os.umask(0o077)
    check(0 <= index < len(MATRIX) and digest(work / "plan.md") == PLAN, "plan digest")
    m, w = MATRIX[index]
    check(
        digest(Path(base.__file__)) == FILTER
        and digest(Path(base.probe.__file__)) == PROBE,
        "QK inputs",
    )
    code = base.limit.__code__
    old = (65535, 49152, 32768)
    check(code.co_consts.count(old) == 1, "window guard")
    const = tuple((w,) if item == old else item for item in code.co_consts)
    limit = FunctionType(code.replace(co_consts=const), base.limit.__globals__)
    tag = f"g11-{index:02}"
    plan = {"mtu": m + 40, "runs": [{"id": tag, "advertised_B": w}]}
    signal.signal(signal.SIGTERM, base.probe.stop)
    signal.signal(signal.SIGALRM, base.probe.stop)
    signal.alarm(145)
    with patch.multiple(base, limit=limit, PLAN=digest(work / "plan.md")):
        base.run(plan, tag, work / tag)


PLAN = "e2e79af915b354fd77d509208cc2b6ef5de7f7715b458331672be6ed9aef8e58"


def guest_read(frames, read, m):
    """Keep ordered data lengths and the number of interposed RX frames."""
    low, high = read["capture_index"]
    events = [e for e in frames[low:high] if e["service"] == "smb"]
    first = next(i for i, e in enumerate(events) if e["direction"] == "tx")
    check(first > 0 and events[first - 1]["length"] == 223, "request")
    stream = []
    for event in events[first:]:
        if event["direction"] == "rx":
            check(event["length"] == 60, "ACK")
            if stream[-1] < 0:
                stream[-1] -= 1
            else:
                stream.append(-1)
        else:
            stream.append(event["length"] - 54)
    check(
        [n for n in stream if n > 0] == read["tcp_payload_B"] and max(stream) == m,
        "frame lengths",
    )
    return {"total_B": read["direct_tcp_B"], "stream": stream}


def load_arm(work, index):
    from contextlib import redirect_stdout
    from io import StringIO

    from qk01.eth06.qk_tcp import verify_window as base

    m, w = MATRIX[index]
    folder = work / f"g11-{index:02}"
    paths = [folder / f"{name}.json" for name in ("geometry", "result", "link")]
    frames, result, link = (json.loads(p.read_bytes()) for p in paths)
    check(
        link["runner_sha256"] == FILTER
        and link["plan_sha256"] == PLAN
        and link["advertised_B"] == w
        and result["runner"] == PROBE
        and result["mtu_B"] == m + 40,
        "configuration",
    )
    # Keep the W02 content, framing and coverage checks, replacing only its MTU whitelist.
    code = base.verify_data.__code__
    old = (1488, 1500)
    check(code.co_consts.count(old) == 1, "MTU guard")
    const = tuple((m + 40,) if item == old else item for item in code.co_consts)
    verify = FunctionType(code.replace(co_consts=const), base.verify_data.__globals__)
    with redirect_stdout(StringIO()):
        verify(result, frames, Path(base.__file__).with_name("probe_window.py"), w)
    shape = result["shape"]
    syn, reply = shape["syn"]
    check(
        syn["raw_window"] == w
        and reply["advertised_mss"] == m
        and all(
            e["scale"] is None and not e["timestamp"] and not e["sack_permitted"]
            for e in (syn, reply)
        )
        and all(
            item["ip_B"] == item["tcp_B"] == 20 for item in shape["tx_data_headers"]
        )
        and link["counters"] == {"syn": 1, "ack": shape["client_acks"]},
        "headers",
    )
    setup = {
        k: result[k]
        for k in (
            "images",
            "samba",
            "driver",
            "service",
            "qk_inputs",
            "libraries",
            "scenario",
        )
    }
    return setup, {
        "mss": m,
        "window_B": w,
        "client_acks": shape["client_acks"],
        "pcap": result["pcap_sha256"],
        "sources": {p.name: digest(p) for p in paths},
        "reads": [guest_read(frames, r, m) for r in result["reads"][:-1]],
    }


def extract(work):
    check(digest(work / "plan.md") == PLAN, "plan digest")
    setup, arms = zip(*(load_arm(work, i) for i in range(len(MATRIX))), strict=True)
    check(all(s == setup[0] for s in setup), "configuration drift")
    return {
        "schema": "sim07c-half-witness-v1",
        "plan": PLAN,
        "filter": FILTER,
        "probe": PROBE,
        "setup": setup[0],
        "arms": list(arms),
    }


def bursts(read, m):
    stream = read["stream"]
    check(
        stream and stream[0] > 0 and max(stream) == m and 0 not in stream, "TX bounds"
    )
    groups = []
    first_cut = None
    n = 0
    sent = 0
    for value in stream:
        if value < 0:
            check(n > 0, "adjacent ACK runs")
            groups.append(n)
            n = 0
        else:
            n += 1
            sent += value
            if value < m and sent < read["total_B"] and first_cut is None:
                first_cut = sent
    if n:
        groups.append(n)
    check(sent == read["total_B"] and len(groups) >= 2, "length or groups")
    return {
        "first_two": groups[:2],
        "third": groups[2] if len(groups) > 2 else None,
        "first_short_B": first_cut,
    }


def score(arm):
    from collections import Counter

    m, w = arm["mss"], arm["window_B"]
    k = w // (2 * m)
    prefix = 2 * k * m
    residual = w - prefix
    expected = (w if residual >= m else prefix + w) if w % m else None
    check(len(arm["reads"]) == 10, "ten READs")
    first, *rows = [bursts(read, m) for read in arm["reads"]]

    def hits(q):
        return sum(row["first_two"] == [q, q] for row in rows)

    return {
        "mss": m,
        "window_B": w,
        "k": k,
        "residual_B": residual,
        "expected_short_B": expected,
        "first_read": first,
        "n": len(rows),
        "half_hits": hits(k),
        "fixed_hits": hits(16),
        "third_hits": hits(w // (3 * m)),
        "cut_hits": sum(row["first_short_B"] == expected for row in rows),
        "first_three": dict(
            Counter(
                ",".join(map(str, row["first_two"] + [row["third"]])) for row in rows
            )
        ),
        "cuts": dict(Counter(str(row["first_short_B"]) for row in rows)),
    }


def limits(
    m,
    w,
    *,
    max_window=None,
    cwnd=64,
    flight=0,
    gso_B=65536,
    gso_segs=100,
    rate_Bps=4194304,
    rtt_us=200,
    divisor=3,
    available_B=None,
):
    """Conditional Linux 6.12.119 arithmetic, not an execution of tcp_write_xmit."""
    top = max_window if max_window is not None else w
    check(
        2 * m <= w <= top and divisor > 0 and 0 <= flight and 0 < cwnd, "model domain"
    )
    # Large writes, no MSG_OOB, max_window above TCP_MSS_DEFAULT, 20 B TCP header.
    goal = max(1, min(min(top // 2, gso_B) // m, gso_segs))
    quota = max(0, min(max(cwnd // 2, 1), cwnd - flight))
    # Hypothetical pacing shift 10, tcp_tso_rtt_log 9, min_tso_segs 2.
    r = rtt_us >> 9
    extra = gso_B >> r if r < 32 else 0
    budget = min(gso_B, (rate_Bps >> 10) + extra)
    autosize = min(max(2, budget // m), gso_segs)
    space = w if available_B is None else available_B
    check(0 <= space <= w, "residual window")
    limit = min(space, max(0, cwnd - flight) * m)
    chunk = min(w, cwnd * m) // divisor
    return {
        "goal_segments": goal,
        "cwnd_quota": quota,
        "auto_segments": autosize,
        "quota_after_auto": min(autosize, quota),
        "defer_chunk_B": chunk,
        "available_B": limit,
        "chunk_pass": limit >= chunk,
    }


def report(data):
    from .geometry import corpus

    check(
        data["schema"] == "sim07c-half-witness-v1"
        and data["plan"] == PLAN
        and data["probe"] == PROBE
        and data["filter"] == FILTER,
        "source",
    )
    arms = data["arms"]
    check(
        [(a["mss"], a["window_B"]) for a in arms] == MATRIX
        and len({a["pcap"] for a in arms}) == len(MATRIX),
        "matrix",
    )
    setup = data["setup"]
    check(
        setup["service"]["encrypted"]
        and setup["service"]["dialect"] == "SMB3.1.1"
        and setup["driver"] == "8139cp"
        and setup["samba"] == "4.22.11",
        "service",
    )
    sizes = [122880, 122944, 120032, 120048, 120064]
    for arm in arms:
        check(
            [read["total_B"] for read in arm["reads"]]
            == [n + 136 for n in sizes + sizes[::-1]],
            "READ sizes",
        )
    rows = [score(a) for a in arms]
    history = []
    for key, (w, reads) in corpus().items():
        if key.startswith(("W02", "W03")):
            for total, events in reads:
                stream = []
                for n, _ in events:
                    if n or not stream or stream[-1] > 0:
                        stream.append(n or -1)
                    else:
                        stream[-1] -= 1
                history.append(
                    bursts({"total_B": total, "stream": stream}, 1448)["first_two"]
                    == [w // 2896] * 2
                )
    return {
        "schema": "sim07c-half-v1",
        "guest": True,
        "fit_allowed": False,
        "historical_n": len(history),
        "historical_hits": sum(history),
        "totals": {
            key: sum(row[key] for row in rows)
            for key in ("n", "half_hits", "fixed_hits", "third_hits", "cut_hits")
        },
        "rows": rows,
        "sensitivity": {
            key: limits(1448, 46336, **params)
            for key, params in {
                "reference": {},
                "previous_larger": {"max_window": 65535},
                "cold": {"cwnd": 10},
                "cwnd_32": {"cwnd": 32},
                "inflight": {"cwnd": 32, "flight": 24},
                "cap8": {"gso_segs": 8},
                "high_rtt": {"rtt_us": 3072},
                "div3": {"available_B": 12 * 1448},
                "div2": {"available_B": 12 * 1448, "divisor": 2},
            }.items()
        },
    }
