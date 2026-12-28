# SPDX-License-Identifier: GPL-3.0-or-later
"""Admission, progress and arithmetic after a CAP return. See RETURNS.md."""

import json
from collections import Counter
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import median
from struct import iter_unpack
from typing import NamedTuple

from ..measure import decode

PUBLIC = (
    Path(__file__).resolve().parents[4]
    / "wiki/docs/testing/evidence/sim08/v1/guest.json"
)
PIN = "34b2895f67284735e15fd5f0016587afecbb407c1b2be64c8908b2fa905172a2"
BLOCKS = 8191
SEC = 1_000_000


def require(condition):
    if not condition:
        raise ValueError("inconsistent S5 CAP return or SIM-08 reference")


def sources():
    raw = PUBLIC.read_bytes()
    require(sha256(raw).hexdigest() == PIN)
    rows = {}
    for job, session in json.loads(raw).items():
        for i, row in enumerate(session["rows"]):
            if row.get("md"):
                file = f"b03-{i}/s5.bin"
                rows[f"{job}-{i}"] = (Path(job) / file, session["raw"][file], row)
    require(len(rows) == 18)
    return rows


class Resume(NamedTuple):
    # Times of entry and return already in guest.json (sleeps_ns), same order.
    before_age: int
    after_age: int
    before_speed: int
    after_speed: int
    issued: int
    done: int
    pending_in: int
    completed: int
    pending_out: int
    last_completion_us: int
    decision_us: int
    issued_next: int
    completed_next: int
    first_issue_us: int
    last_issue_us: int


def fine(row):
    return row["profile"] in ("fine", "smooth", "tight")


def extract_one(raw, row):
    """Check all records against v1, then partition by raw stream order even for equal timestamps."""
    md, t0, _ = decode(raw, fine(row), row["cap"])
    require(all(row["md"][k] == v for k, v in md.items()))
    # S5 ABI 1, record tuple is stamp, pid, group, event, minor, then event data.
    stream = list(iter_unpack("<QIHH12I", raw[64:]))
    start_mark = stream[0][10]
    caps = []
    decision = None
    for i, r in enumerate(stream):
        if r[3] == 6:
            decision = r
        elif r[3] == 7 and r[6] == 1:
            caps.append((i, decision))
    result = []
    for j, (a, before) in enumerate(caps):
        stop = caps[j + 1][0] if j + 1 < len(caps) else len(stream) - 1
        b = next(i for i in range(a + 1, stop) if stream[i][3] == 8)
        entry, leave = stream[a], stream[b]
        asleep = stream[a + 1 : b]
        awake = stream[b + 1 : stop]
        after = next(r for r in awake if r[3] == 6)
        sent = [r[0] for r in awake if r[3] == 3]
        retired = [r[0] for r in asleep if r[3] == 4]
        require(before[9:12] == after[9:12] == (start_mark, 0, 0))
        require(
            before[12] == after[12] and after[14] - before[14] == 128 * len(retired)
        )
        require(not any(r[3] == 3 for r in asleep))
        require([entry[0] - t0, leave[0] - t0] == md["sleeps_ns"][j])
        require(all(n % 128 == 0 for n in (before[12], before[14], entry[7], leave[7])))
        require(all(r[0] % 1000 == 0 for r in stream[a:stop]))
        record = Resume(
            (before[5] - start_mark) & 0xFFFFFFFF,
            (after[5] - start_mark) & 0xFFFFFFFF,
            before[6],
            after[6],
            before[12] // 128,
            before[14] // 128,
            entry[7] // 128,
            len(retired),
            leave[7] // 128,
            (retired[-1] - entry[0]) // 1000 if retired else -1,
            (after[0] - leave[0]) // 1000,
            len(sent),
            sum(r[3] == 4 for r in awake),
            (sent[0] - leave[0]) // 1000 if sent else -1,
            (sent[-1] - leave[0]) // 1000 if sent else -1,
        )
        result.append(list(record))
    return result


def extract(path):
    data = {}
    for key, (relative, digest, row) in sources().items():
        raw = (path / relative).read_bytes()
        require(sha256(raw).hexdigest() == digest)
        data[key] = extract_one(raw, row)
    return {"guest_sha256": PIN, "columns": list(Resume._fields), "returns": data}


def stats(x):
    return [min(x), median(x), max(x)] if x else []


def summarize(row, records):
    """Independently recover speed, count rechecks and validate inter-wait conservation."""
    md = row["md"]
    naps = md["sleeps_ns"]
    require(
        len(records) == len(naps) > 0
        and all(len(r) == len(Resume._fields) for r in records)
    )
    cap = row["cap"] * 1024
    scale = 100 if fine(row) else 1
    duration = md["duration_ns"] // 1000
    serial = [Resume(*r) for r in records]
    clusters = []
    counts = Counter(
        traces=1,
        no_issue=0,
        unchanged_den=0,
        unchanged_operands=0,
        would_pass_before=0,
        no_issue_with_progress=0,
        completed_before_no_issue=0,
        no_issue_wall_us=0,
    )
    residual = Counter()
    no_issue = []
    positive = []
    sleep = []
    last = []
    pending = []
    for i, r in enumerate(serial):
        require(all(type(v) is int for v in r))
        start, exit_ = [n // 1000 for n in naps[i]]
        nxt = serial[i + 1] if i + 1 < len(serial) else None
        stop = naps[i + 1][0] // 1000 if nxt else duration
        require(0 <= r.before_age <= r.after_age and 0 <= r.decision_us <= stop - exit_)
        require(not nxt or r.after_age <= nxt.before_age)
        require(0 <= r.done <= r.issued <= BLOCKS and r.pending_in == r.issued - r.done)
        require(
            0 <= r.completed <= r.pending_in
            and r.pending_out == r.pending_in - r.completed
        )
        require(
            (0 <= r.last_completion_us <= exit_ - start)
            if r.completed
            else r.last_completion_us == -1
        )
        require(r.issued_next >= 0 and r.completed_next >= 0)
        require(r.issued + r.issued_next == (nxt.issued if nxt else BLOCKS))
        require(
            r.done + r.completed + r.completed_next == (nxt.done if nxt else BLOCKS)
        )
        pre = r.before_age // (100 // scale) + 1
        post = r.after_age // (100 // scale) + 1
        num = r.done * 64 * scale
        updated = num + r.completed * 64 * scale
        upper = r.issued * 64 * scale
        require(num // pre + 1 == r.before_speed > cap)
        require(
            updated // post + 1 == r.after_speed
            and (r.after_speed > cap) == (r.issued_next == 0)
        )
        counts["upper_misses"] += int((upper // post >= cap) != (r.issued_next == 0))
        counts["returns"] += 1
        counts["pending_returns"] += int(r.pending_out > 0)
        counts["completed_in_sleep"] += r.completed
        counts["with_progress"] += int(r.completed > 0)
        if r.completed:
            last.append(r.last_completion_us)
        if r.pending_out:
            pending.append(
                [
                    exit_,
                    r.pending_in,
                    r.pending_out,
                    updated // cap + 1 - post,
                    upper // cap + 1 - post,
                ]
            )
        sleep.append(exit_ - start)
        if i == 0 or serial[i - 1].issued_next:
            clusters.append([start, exit_, 1])
        else:
            clusters[-1][1] = exit_
            clusters[-1][2] += 1
        if r.issued_next:
            require(
                r.decision_us <= r.first_issue_us <= r.last_issue_us <= stop - exit_
            )
            positive.append(r.issued_next * 64)
        else:
            require(nxt is not None and r.first_issue_us == r.last_issue_us == -1)
            no_issue.append(stop - exit_)
            counts["no_issue"] += 1
            counts["unchanged_den"] += int(pre == post)
            counts["unchanged_operands"] += int(pre == post and not r.completed)
            counts["would_pass_before"] += int(num // post < cap)
            counts["no_issue_with_progress"] += int(r.completed > 0)
            counts["completed_before_no_issue"] += r.completed
            counts["no_issue_wall_us"] += stop - exit_
            residual[str(updated // cap + 1 - post)] += 1
    counts["clusters"] = len(clusters)
    counts["post_return_blocks"] = sum(positive) // 64
    counts["initial_blocks"] = serial[0].issued
    counts["duration_us"] = duration
    require(
        len(positive) == len(clusters)
        and counts["post_return_blocks"] + serial[0].issued == BLOCKS
    )
    ticks = row["ticks_total"]
    counts["bracket_busy_ticks"] = sum(ticks) - sum(ticks[3:5])
    return {
        "counts": dict(counts),
        "rates": rates(counts),
        "positive_KiB": stats(positive),
        "first_issue_us": stats([r.first_issue_us for r in serial if r.issued_next]),
        "issue_span_us": stats(
            [r.last_issue_us - r.first_issue_us for r in serial if r.issued_next]
        ),
        "no_issue_us": stats(no_issue),
        "nap_us": stats(sleep),
        "last_completion_us": stats(last),
        "pending": pending,
        "cluster_us": stats([b - a for a, b, n in clusters]),
        "spacing_us": stats([v[0] - u[0] for u, v in pairwise(clusters)]),
        "lengths": dict(Counter(str(c[2]) for c in clusters)),
        "remaining_steps": dict(residual),
        "completion_f1": md["harmonics"][1],
    }


def rates(c):
    return {
        "returns_s": round(SEC * c["returns"] / c["duration_us"], 4),
        "positive_pct": round(100 * c["clusters"] / c["returns"], 3),
        "clusters_s": round(SEC * c["clusters"] / c["duration_us"], 4),
        "no_issue_pct": round(100 * c["no_issue"] / c["returns"], 3),
        "KiB_per_return": round(64 * c["post_return_blocks"] / c["returns"], 3),
        "KiB_per_positive": round(64 * c["post_return_blocks"] / c["clusters"], 3),
        "check_MiB_s": round(SEC * BLOCKS / 16 * c["traces"] / c["duration_us"], 4),
    }


def report(extracted):
    source = sources()
    require(
        extracted["guest_sha256"] == PIN
        and extracted["columns"] == list(Resume._fields)
    )
    require(extracted["returns"].keys() == source.keys())
    traces = {}
    groups = {}
    for key, (_, _, row) in source.items():
        s = summarize(row, extracted["returns"][key])
        traces[key] = s
        labels = ["all"]
        if row["cap"] == 32 and row["kib"] == 1024:
            labels.append(row["profile"] if key != "smooth3-0" else "smooth_restart")
        for label in labels:
            groups.setdefault(label, Counter()).update(s["counts"])
    return {
        "traces": traces,
        "groups": {
            k: {"counts": dict(c), "rates": rates(c)} for k, c in groups.items()
        },
    }
