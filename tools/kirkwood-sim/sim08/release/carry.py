"""Independent scaled-sector oracle. The kernel fixture has separate whole and residue."""

from dataclasses import dataclass

from ..measure import check
from .pacing import MASK, TICK, compact


@dataclass
class Carry:
    last: int = 0
    limit: int = 0
    credit: int = 0
    previous: int = 0
    batch: int = 8

    def step(self, tick, rate, delta):
        check(1000 <= rate <= 1000000 and 0 <= delta <= 383)
        target = max(512, 8 * rate // 50) * 50
        bound = max(512, 12 * rate // 50) * 50
        if self.limit != rate:
            self.credit = 383 * 50 if self.limit else target
            self.limit = rate
        else:
            self.credit = min(bound, self.credit + ((tick - self.last) & MASK) * rate)
        self.last = tick
        self.credit -= delta * 50
        check(self.credit >= 0)
        if self.credit >= 383 * 50:
            return 0
        return min(10, (target - self.credit + rate - 1) // rate)

    def update(self, now, issued, rate):
        delta = issued * 2 - self.previous
        self.previous = 2 * issued
        return self.step(now // TICK, rate, delta)


def report():
    return [
        [
            c,
            l,
            w,
            s,
            *compact(
                Carry(),
                capacity=c,
                cap=l,
                wake=w,
                pause=(5000000, 2000000) if s else None,
            ),
        ]
        for c, l in [(30, 32), (96, 32), (96, 8), (10, 1), (96, 33.125)]
        for w in [0, 20000]
        for s in [0, 1]
    ]
