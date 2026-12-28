# SPDX-License-Identifier: GPL-3.0-or-later
"""G13. Local observed ACK timing and a separate closed-loop credit model."""

from bisect import bisect_left
from collections import Counter, deque
from heapq import heappop, heappush
from itertools import pairwise, product
from statistics import median

from . import gro
from .bridge import check


def observed(data, windows):
    src = gro.read(gro.SOURCE)
    check(windows["capture"] == data["capture"] == src["capture_sha256"], "clock")
    lim = gro.split([g for r in data["reads"][:24] for g in r["dt"]])
    result = {}
    for i, (r, w, ref) in enumerate(
        zip(data["reads"], windows["reads"], src["observer"]["delivery"], strict=True),
        1,
    ):
        ts, spans = gro.decode_row(r, ref)
        a = w["acks"]
        dates = [x[0] for x in a]
        check(
            w["read"] == i
            and dates == sorted(dates)
            and dates[0] < 0 <= ts[0]
            and dates[-1] <= ts[-1],
            "ACK scope",
        )
        gap = next((b for (_, b), (a, _) in pairwise(spans) if a > b), 0)
        for u, v in gro.cluster(r["dt"], lim)[1:-1]:
            key = "47" if i == 47 else ("1-24" if i <= 24 else "25-49 except 47")
            subset = (
                "47 before"
                if max(b for _, b in spans[:v]) <= gap
                else "47 from first gap"
            )
            j = bisect_left(dates, ts[u])
            k = bisect_left(dates, ts[v])
            n = v - u
            exact = (
                k == j + 1
                and a[j - 1][1] == spans[u][0]
                and a[j][1] == spans[v - 1][1]
                and a[j][1] - a[j - 1][1] == n * gro.MSS
                and dates[j] >= ts[v - 1]
                and all(x[1] == y[0] for x, y in pairwise(spans[u:v]))
            )
            result.setdefault(key, []).append(
                (
                    n,
                    k - j,
                    exact,
                    dates[j] - ts[v - 1] if exact else None,
                    any(b - a <= 20000 for a, b in pairwise(dates[j:k])),
                )
            )
            if i == 47:
                result.setdefault(subset, []).append(result[key][-1])

    def summarize(rows):
        good = [dt for _, _, exact, dt, _ in rows if exact]
        return {
            "groups": len(rows),
            "acks": dict(Counter(k for _, k, *_ in rows)),
            "same_span": len(good),
            "after_last_median_ns": median(good) if good else None,
            "two_ACK_within_20us": sum(x[-1] for x in rows),
        }

    return {
        key: {
            str(n): summarize([r for r in rows if r[0] == n or not n])
            for n in (0, 14, 15, 16)
        }
        for key, rows in result.items()
    }


def simulate(
    period=192000,
    credit=32,
    pair=False,
    refill=16,
    ring=64,
    production=0,
    reverse=0,
    count=724,
):
    """Integer ns. Stop before loss recovery. All data are full MSS."""
    check(
        min(ring, refill, credit, count) > 0 and min(period, production, reverse) >= 0,
        "inputs",
    )
    queue = []
    ready = deque()
    free = ring
    sent = acked = line = back = next_irq = cleaned = peak = 0
    busy = False
    groups = []
    ack_out = []
    ack_in = []
    sends = []
    gro_times = []
    batch = 0
    failed = None

    def add(t, kind, seq):
        heappush(queue, (t, kind, seq))

    add(0, "return", 0)
    while queue:
        t, kind, idx = heappop(queue)
        if kind == "return":
            if idx:
                ack_in.append((t, idx - acked))
            acked = idx
            while sent < min(count, acked + credit):
                release = max(t, sent * production)
                sends.append(release)
                line = max(release, line) + gro.FRAME
                sent += 1
                add(line, "arrival", sent)
        elif kind == "arrival":
            if free == 0:
                failed = idx
                break
            free -= 1
            peak = max(peak, ring - free)
            add(t + 1000, "dma", idx)
        elif kind == "dma":
            ready.append(idx)
            if not busy:
                busy = True
                add(max(t, next_irq), "poll", idx)
        elif kind == "poll":
            next_irq = t + period
            batch = 0
            add(t + 800, "service", ready.popleft())
        else:
            check(kind == "service" and len(gro_times) + 1 == idx, "order")
            gro_times.append(t)
            batch += 1
            cleaned += 1
            if cleaned >= refill or not ready:
                free += cleaned
                cleaned = 0
            if (pair and batch % 2 == 0) or not ready:
                ack_out.append(t)
                release = ((t + reverse - 1) // reverse) * reverse if reverse else t
                back = max(back, release) + 720
                add(back + 10000, "return", idx)
            if ready:
                add(t + 800, "service", ready.popleft())
            else:
                groups.append(batch)
                busy = False
    if not failed:
        check(
            acked == sent == sum(groups) == count
            and free == ring
            and sum(n for _, n in ack_in) == count,
            "drain",
        )

    def peak20(ts):
        return gro.peak(ts, 20000) if ts else 0

    return {
        "period_ns": period,
        "credit": credit,
        "pair": pair,
        "refill": refill,
        "ring": ring,
        "production_ns": production,
        "reverse_ns": reverse,
        "first_drop": failed,
        "peak_used": peak,
        "groups": dict(Counter(groups)),
        "acks": len(ack_out),
        "ack_out_peak20": peak20(ack_out),
        "ack_in_peak20": peak20([t for t, _ in ack_in]),
        "largest_release": max((n for t, n in ack_in), default=0),
        "tx_peak20_after_initial": peak20(sends[credit:]),
        "gro_peak20": peak20(gro_times),
        "completion_ns": None if failed else gro_times[-1],
    }


def report(data, windows):
    return {
        "observed": observed(data, windows),
        "matrix": [
            simulate(*a)
            for a in product((0, 96000, 192000, 256000), (8, 16, 32, 64), (False, True))
        ],
        "refill": [
            simulate(refill=n, ring=r) for n, r in product((1, 8, 16, 32), (8, 16, 64))
        ],
        "return_path": [
            simulate(period=0, pair=True, reverse=v, production=p)
            for v, p in product((0, 192000), (0, 350000))
        ],
    }
