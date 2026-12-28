# SPDX-License-Identifier: GPL-3.0-or-later
"""QK-W02–04. Predict only from the observed prefix, then inspect divergence."""

import functools
import gzip
import itertools
import json
import operator
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median

from qk01.eth06.qk_tcp.verify_credit import MSS, predict
from qk01.eth06.qk_tcp.verify_window import check

ROOT = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/eth06"
PINS = (
    "5b21bcc3fadd900137b0288b4203af5d3a96091595151794c01666e01d57010a",
    "407d53b5a3e56464bae563b871a3f2b9909f34de11d32305a75ab4cfb78a60cd",
    "8deb575b1c6a314d507121dc18629c98c413afe61a448dec862439e0ac06133b",
)
PLAN = "005c04ee00ca020a69216cf9ab5f5dea215121f2db89485798c0a2bd42885ebb"
RULES = ("recent", "prior", "age")


def stream(frames, read, w):
    """Build a relative stream of (TCP payload bytes or zero for RX, virtual µs)."""
    a, b = read["capture_index"]
    flow = [f for f in frames[a:b] if f["service"] == "smb"]
    first = next(i for i, f in enumerate(flow) if f["direction"] == "tx")
    check(first > 0 and flow[first - 1]["length"] == 223, "request")
    start = flow[first]["t_us"]
    offset = ack = 0
    events = []
    cuts = iter(read["short_segments"])
    for f in flow[first:]:
        if f["direction"] == "rx":
            check(f["length"] == 60, "ACK shape")
            ack = offset
            n = 0
        else:
            n = f["length"] - 54
            check(0 < n <= MSS, "TX size")
            offset += n
            if n < MSS:
                cut = next(cuts)
                check(
                    (cut["end_B"], cut["frame_index"], cut["space_after_B"])
                    == (offset, f["seq"], w + ack - offset),
                    "ACK proxy at short TX",
                )
        events.append((n, f["t_us"] - start))
    check(
        next(cuts, None) is None and offset == read["request_B"] + 136, "frame coverage"
    )
    check([n for n, _ in events if n] == read["tcp_payload_B"], "payload trace")
    check(all(a[1] <= b[1] for a, b in itertools.pairwise(events)), "clock")
    return events


def corpus():
    seen = set()
    out = {}
    for v, pin in enumerate(PINS, 1):
        raw = (ROOT / f"qk-window-v{v}/window.json.gz").read_bytes()
        check(sha256(raw).hexdigest() == pin, "W input")
        for arm, run in sorted(json.loads(gzip.decompress(raw)).items()):
            r = run["result"]
            w = run["link"]["advertised_B"]
            check(
                r["pcap_sha256"] not in seen
                and r["shape"]["all_contiguous"]
                and r["mtu_B"] == 1488
                and r["service"]["encrypted"],
                "connection",
            )
            seen.add(r["pcap_sha256"])
            rows = [
                (read["request_B"] + 136, stream(run["geometry"], read, w))
                for read in r["reads"][1:-1]
            ]
            check(len(rows) == 9, "READs")
            out[f"W0{v + 1}{arm}"] = (w, rows)
    check(len(out) == 12, "connections")
    return out


def prefix(events, w, total, threshold):
    """Online stop: no terminal segment, sample count or future timing as inputs."""
    sent = last = 0
    groups = []
    for n, t in events:
        if not n:
            if groups and groups[-1][0] == sent:
                groups.pop()
            groups.append((sent, t))
            continue
        sent += n
        if n < MSS:
            last = sent
        if sent >= threshold:
            check(sent < total and len(groups) >= 2, "short prediction horizon")

            def tail(cut):
                return (total - cut - 1) % MSS + 1

            def edge(i, sent=sent, last=last):
                candidate = groups[i][0] + w
                return tail(candidate if sent < candidate < total else last)

            return {
                "frame": tail(0),
                "first": tail(predict(w)["expected_end_B"]),
                "last": tail(last),
                "recent": edge(-1),
                "prior": edge(-2),
                "age_us": t - groups[-1][1],
                "at_us": t,
                "remaining_B": total - sent,
            }
    raise ValueError("short trace")


def examples(data, threshold):
    result = {}
    for name, (w, rows) in data.items():
        series = []
        for total, events in rows:
            x = prefix(events, w, total, threshold)
            target, t = next(p for p in reversed(events) if p[0])
            series.append((x, target, t - x["at_us"]))
        result[name] = series
    return result


def score(rows, rule, bound):
    errors = []
    for x, target, _ in rows:
        key = rule
        if key == "age":
            key = "prior" if x["age_us"] < bound else "recent"
        errors.append(abs(x[key] - target))
    return {"hits": errors.count(0), "absolute_sum_B": sum(errors)}


def train(dev):
    check(
        len(dev) == 8 and all(k.startswith(("W02", "W03")) for k in dev),
        "training split",
    )
    rows = functools.reduce(operator.iadd, dev.values(), [])
    bound = median(x["age_us"] for x, _, _ in rows)
    winner = max(RULES, key=lambda r: score(rows, r, bound)["hits"])
    return winner, bound


def compare(samples):
    dev = {k: v for k, v in samples.items() if not k.startswith("W04")}
    test = {k: v for k, v in samples.items() if k.startswith("W04")}
    check(len(test) == 4 and not dev.keys() & test.keys(), "held-out connections")
    winner, bound = train(dev)

    def summary(data):
        rows = functools.reduce(operator.iadd, data.values(), [])
        leads = [t for _, _, t in rows]
        return {
            "reads": len(rows),
            "lead_us": [min(leads), median(leads), max(leads)],
            "min_remaining_B": min(x["remaining_B"] for x, _, _ in rows),
            "scores": {
                r: score(rows, r, bound) for r in ("frame", "first", "last", *RULES)
            },
            "gain_per_connection": {
                name: score(v, winner, bound)["hits"] - score(v, "last", bound)["hits"]
                for name, v in data.items()
            },
        }

    a, b = summary(dev), summary(test)
    passes = (
        all(sum(x["gain_per_connection"].values()) > 0 for x in (a, b))
        and sum(z > 0 for z in b["gain_per_connection"].values()) >= 3
    )
    return {
        "chosen": winner,
        "median_age_us": bound,
        "development": a,
        "transfer": b,
        "passes": passes,
    }


def after_cut(events):
    idx = next(i for i, (n, _) in enumerate(events) if 0 < n < MSS)
    end = max(i for i, (n, _) in enumerate(events) if n)
    return events[idx + 1 : end + 1], sum(n for n, _ in events[: idx + 1])


def divergence(a, b):
    """Compare event order separately from packet sizes and elapsed times."""
    left, cut = after_cut(a)
    right, other = after_cut(b)
    check(cut == other, "different initial cuts")

    def first(x, y):
        for i, (v, u) in enumerate(zip(x, y)):
            if v[0] != u[0]:
                return {
                    "offset_B": cut + sum(n for n, _ in x[:i]),
                    "lengths_B": [v[0], u[0]],
                    "at_us": [v[1], u[1]],
                }
        check(len(x) == len(y), "incomplete pair")
        return None

    diff = first(left, right)
    tx = first([p for p in left if p[0]], [p for p in right if p[0]])
    return {
        "tail_B": [left[-1][0], right[-1][0]],
        "cut_B": cut,
        "event": diff,
        "tx": tx,
        "rx_precedes": bool(diff and 0 in diff["lengths_B"]),
    }


def pairs(data):
    summary = Counter()
    changed = []
    future = {str(k): Counter() for k in (64, 96, 112)}
    for name, (w, rows) in data.items():
        for i in range(4):
            (total, a), (other, b) = rows[i], rows[7 - i]
            check(total == other, "pair length")
            diff = divergence(a, b)
            discordant = diff["tail_B"][0] != diff["tail_B"][1]
            kind = "different" if discordant else "equal"
            summary[kind] += 1
            summary[kind + "_rx_first"] += diff["rx_precedes"]
            summary[kind + "_tx_changed"] += diff["tx"] is not None
            if discordant:
                for k, counts in future.items():
                    threshold = int(k) * 1024
                    if diff["tx"]["offset_B"] >= threshold:
                        predictions = [
                            prefix(series, w, total, threshold)["recent"]
                            for series in (a, b)
                        ]
                        counts["unseen_tx_forks"] += 1
                        counts["unseen_event_forks"] += (
                            diff["event"]["offset_B"] >= threshold
                        )
                        counts["predicted_distinct"] += predictions[0] != predictions[1]
                        counts["both_exact"] += predictions == diff["tail_B"]
                changed.append(
                    {
                        "connection": name,
                        "W_B": w,
                        "reads": [i + 2, 9 - i],
                        "payload_B": total - 136,
                        **diff,
                    }
                )
    return {
        "summary": dict(summary),
        "discordant": changed,
        "future_forks": {k: dict(v) for k, v in future.items()},
    }


def report():
    data = corpus()
    return {
        "schema": "sim07c-geometry-v1",
        "retrospective": True,
        "fit_allowed": False,
        "source_sha256": list(PINS),
        "plan_sha256": PLAN,
        "pairs": pairs(data),
        "prefix_KiB": {
            str(k): compare(examples(data, k * 1024)) for k in (64, 96, 112)
        },
    }
