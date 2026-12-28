"""Equivalent discrete clock using integer sectors and a separate fractional carry."""

from dataclasses import dataclass
from itertools import product

from ..measure import check
from .pacing import MASK, TICK, compact, simulate


@dataclass
class Sectors:
    whole: int = 0
    remainder: int = 0
    limit: int = 0
    last: int = 0
    sent: int = 0
    batch: int = 8  # use cancellable timer

    def update(self, now, issued, rate):
        tick = (now // TICK) & MASK
        step = 2 * rate
        target = max(51200, self.batch * step)
        bound = max(51200, 12 * step) + 25598
        if self.limit != rate:
            total = 25600 if self.limit else target
            self.limit = rate
        else:
            total = min(
                bound,
                100 * self.whole + self.remainder + ((tick - self.last) & MASK) * step,
            )
        self.last = tick
        sectors = 2 * issued
        delta = sectors - self.sent
        self.sent = sectors
        check(0 <= delta <= 256 and total >= delta * 100)
        self.whole, self.remainder = divmod(total - 100 * delta, 100)
        if self.whole >= 256:
            return 0
        for n in range(1, 10):
            if self.whole * 100 + self.remainder + n * step >= target:
                return n
        return 10


def report():
    grid = []
    for c, l, w, stall in product(
        [30, 96], [1, 8, 16, 24, 32, 33.125], [0, 20000], [None, (5000000, 2000000)]
    ):
        options = {"capacity": c, "cap": l, "wake": w, "pause": stall}
        a = simulate(8, **options)
        b = simulate(Sectors(), **options)
        check(a == b)
        grid.append([c, l, w, int(bool(stall)), *compact(Sectors(), **options)])
    for changes in [[(10000000, 8), (11000000, 32)], [(5000000, 16), (5500000, 48)]]:
        check(simulate(8, changes=changes) == simulate(Sectors(), changes=changes))
    cumulative = [divmod(2 * 32768 * tick, 25600) for tick in range(26)]
    return {
        "columns": [
            "capacity",
            "limit",
            "wake_us",
            "stall",
            "MiB_s",
            "waits",
            "empty",
            "peak10_KiB",
            "peak20_KiB",
            "peak100_KiB",
            "end_us",
        ],
        "grid": grid,
        "remainder_per_25_ticks": cumulative,
        "changes": 2,
    }
