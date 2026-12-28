"""Incremental work deadlines. One update per logical window, zero on a retry."""

from dataclasses import dataclass
from itertools import product

from .pacing import HZ, MASK, TICK, WINDOW, ceildiv, peak, simulate


@dataclass
class Deadline:
    lag: int  # permitted late ticks
    batch: int = 0  # early ticks, zero for upstream-like per-window delay
    maximum: int = 0  # windows allowed per activation (0 = unlimited)
    ahead: int = 250
    due: int = 0
    count: int = 0
    previous: int = 0
    last: int = 0
    rate: int = 0

    def update(self, now, issued, rate):
        step = issued - self.previous
        if not (0 <= step <= WINDOW and 1000 <= rate <= 1000000):
            raise ValueError("invalid work or rate")
        self.previous = issued
        self.count += int(step > 0)
        if not self.batch:
            # bcache style delay in whole jiffies, timestamps in ns
            now *= 1000
            tick = TICK * 1000
            self.due += step * 10**9 // rate
            self.due = max(
                now - self.lag * tick, min(now + self.ahead * tick, self.due)
            )
            return max(0, (self.due - now) // tick)
        tick = now // TICK
        if rate != self.rate:
            self.due = 0
            self.rate = rate
        else:
            self.due -= ((tick - self.last) & MASK) * rate
        self.last = tick
        self.due = max(-self.lag * rate, self.due + step * HZ)
        if self.due < self.batch * rate and (
            not self.maximum or self.count < self.maximum
        ):
            return 0
        self.count = 0
        return min(10, max(1, ceildiv(self.due, rate)))


def run(spec, c, l, w, pause):
    gate = Deadline(*spec)
    events, waits, end = simulate(
        gate, c, l, w * 1000, pause=(5000000, 2000000) if pause else None
    )
    batches = [
        b - a
        for a, b in zip(
            [0] + [v[3] for v in waits], [v[3] for v in waits] + [8191 * 64]
        )
    ]
    return [
        round(8191 / 16 * 1e6 / end, 4),
        len(waits),
        batches.count(0),
        max(batches),
        peak(events, 100000, 1),
    ]


def report():
    specs = [(200, 0, 0, 250), (200, 0, 0, 100), (2, 0, 0, 250), (8, 0, 0, 250)]
    specs += list(product((2, 8), (5, 8, 10), (0, 16, 24, 32)))
    grid = [
        [i, c, l, w, p, *run(s, c, l, w, p)]
        for i, s in enumerate(specs)
        for c, l in [(96, 32), (30, 32), (96, 8)]
        for w, p in product([0, 20], [0, 1])
    ]
    candidates = []
    for i, s in enumerate(specs):
        if not s[2]:
            continue
        ref, late = [a[5:] for a in grid if a[:3] == [i, 96, 32] and not a[4]]
        if (
            all(30.4 <= a[0] <= 33.6 and not a[2] and a[3] <= 4096 for a in (ref, late))
            and ref[1] <= 200
            and ref[4] <= 7168
        ):
            candidates.append((ref[1], ref[4], i))
    return {
        "specs": specs,
        "selected": min(candidates)[2] if candidates else None,
        "columns": [
            "id",
            "capacity",
            "limit",
            "late_ms",
            "stall",
            "MiB_s",
            "waits",
            "empty",
            "burst_KiB",
            "peak100_KiB",
        ],
        "grid": grid,
    }
