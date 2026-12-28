"""SIM-08 addendum. One logical read of both mirrors per 64 KiB."""

from collections import deque
from dataclasses import dataclass
from itertools import pairwise, product

from ..governor import BLOCK, SECOND, WINDOW, ceildiv, peak, rate, speed, wheel_deadline

HZ = 100
UNIT = WINDOW * HZ
TICK = SECOND // HZ
MASK = (1 << 32) - 1


@dataclass
class Gate:
    last: int = 0
    limit: int = 0
    credit: int = 0
    charged: int = 0

    def step(self, tick, issued, limit, q):
        if not (1000 <= limit <= 1000000 and q in (1, 2, 5, 8)):
            raise ValueError("outside lab range")
        goal = max(2 * UNIT, q * limit)
        bound = max(2 * UNIT, (q + 4) * limit) + UNIT - 1
        if limit != self.limit:
            self.credit = goal if self.limit == 0 else UNIT
            self.limit = limit
        else:
            self.credit = min(bound, self.credit + ((tick - self.last) & MASK) * limit)
        change = issued - self.charged
        if not 0 <= change <= WINDOW or self.credit < change * HZ:
            raise ValueError("unexpected logical charge")
        self.credit -= change * HZ
        self.last = tick
        self.charged = issued
        if self.credit >= UNIT:
            return 0
        return min(10, ceildiv(goal - self.credit, limit))


def simulate(
    policy,
    capacity=96,
    cap=32,
    wake=0,
    depth=31,
    wheel=True,
    changes=(),
    cancel=None,
    pause=None,
):
    """ARM926 periodic clock. No other I/O. Duration and injected delays in us."""
    if not hasattr(policy, "update") and policy not in (
        1,
        2,
        5,
        8,
        "done",
        "issued",
        "native",
        "smooth",
    ):
        raise ValueError(policy)
    ceiling = rate(cap)
    target = 8191 * BLOCK
    gate = Gate()
    service = ceildiv(BLOCK * SECOND, rate(capacity))
    pending = deque()
    schedule = deque(changes)
    mark = [(0, 0)] * 10
    last = base = ref = sent = done = now = tail = checkpoint = 0
    events = []
    waits = []
    while sent < target:
        if cancel is not None and now >= cancel:
            break
        if pause and now >= pause[0]:
            now += pause[1]
            pause = None
        if sent - checkpoint > target // 16:
            now = max(now, tail)
            checkpoint = sent
        if len(pending) >= depth:
            now = max(now, pending[0])
        while pending and pending[0] <= now:
            pending.popleft()
            done += BLOCK
        if cancel is not None and now >= cancel:
            break
        tail = max(tail, now) + service
        events.append([now, tail, BLOCK])
        pending.append(tail)
        sent += BLOCK
        if sent % WINDOW or sent == target:
            continue
        while cancel is None or now < cancel:
            while schedule and schedule[0][0] <= now:
                ceiling = rate(schedule.popleft()[1])
            tick = now // TICK
            if tick >= mark[last][0] + 300:
                last = (last + 1) % 10
                base, ref = mark[last]
                mark[last] = (tick, done)
            if hasattr(policy, "update"):
                delay = policy.update(now, sent, ceiling)
            elif isinstance(policy, int):
                delay = gate.step(tick, sent, ceiling, policy)
            elif (
                speed(2 * done, 2 * ref, tick - base, HZ, fine=policy != "native")
                <= ceiling
            ):
                delay = 0
            elif policy in ("done", "issued"):
                k = done if policy == "done" else sent
                delay = min(10, (k - ref) * HZ // ceiling - (tick - base))
            else:
                delay = 50 if policy == "native" else 10
            if delay == 0:
                break
            if delay < 1:
                raise ValueError("deadline")
            end = (wheel_deadline(tick, delay) if wheel else tick + delay) * TICK + wake
            if (
                cancel is not None
                and (isinstance(policy, int) or getattr(policy, "batch", 0))
                and now < cancel < end
            ):
                end = cancel + wake
            waits.append([now, end, done, sent])
            now = end
            while pending and pending[0] <= now:
                pending.popleft()
                done += BLOCK
    return events, waits, max(tail, now)


def compact(*args, **kw):
    ev, waits, end = simulate(*args, **kw)
    count = sum(a[3] == b[3] for a, b in pairwise(waits))
    return [
        round(len(ev) * BLOCK * SECOND / (1024 * end), 4),
        len(waits),
        count,
        *[peak(ev, w * 1000, 1) for w in (10, 20, 100)],
        end,
    ]


def report():
    policies = ["native", "smooth", "done", "issued", 1, 2, 5, 8]
    grid = [
        [p, c, l, w, *compact(p, c, l, w * 1000)]
        for p, (c, l), w in product(
            policies, [(10, 8), (30, 32), (48, 32), (96, 32), (128, 32)], (0, 20, 50)
        )
    ]
    valid = [
        p
        for p in (1, 2, 5, 8)
        if all(
            30.4 <= v <= 33.6 and n and miss <= 0.05 * n and top < 7168
            for q, c, l, w, v, n, miss, _, _, top, _ in grid
            if q == p and c == 96 and w <= 20
        )
    ]
    selected = max(valid) if valid else None
    return {
        "columns": [
            "policy",
            "capacity",
            "limit",
            "late_ms",
            "MiB_s",
            "waits",
            "no_issue",
            "peak10_KiB",
            "peak20_KiB",
            "peak100_KiB",
            "end_us",
        ],
        "grid": grid,
        "selected": selected,
        "stall_2s": [[p, *compact(p, pause=(5000000, 2000000))] for p in policies],
        "change_and_cancel": [
            [p, *compact(p, changes=[(10000000, 8), (11000000, 32)], cancel=10200000)]
            for p in policies
        ],
        "depth4_sensitivity": [[p, *compact(p, depth=4)] for p in policies],
    }
