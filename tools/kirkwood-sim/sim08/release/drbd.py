# SPDX-License-Identifier: GPL-3.0-or-later
"""Two clocks. A DRBD-inspired outer controller, local RAID1 admission in sectors."""

from collections import deque
from itertools import pairwise

from ..governor import BLOCK, SECOND, ceildiv, peak, rate

HZ = 100
INTERVAL = HZ // 10
TICK = SECOND // HZ
UNIT = 2 * BLOCK
DOSE = 128 * 2048


class Controller:
    """One signed correction per slot. The startup rule applies again after idle."""

    def __init__(self, steps=4, fill=2048, delay=1, planned=True):
        if steps < 1 or fill < 0 or delay < 0:
            raise ValueError("invalid horizon or target")
        self.fifo = deque([0] * steps)
        self.fill, self.delay, self.planned = fill, delay, planned

    def step(self, returned, flight, limit):
        if min(returned, flight) < 0 or limit <= 0:
            raise ValueError("negative outstanding work or invalid limit")
        n = len(self.fifo)
        want = (
            limit * n
            if not (returned + flight)
            else self.fill or returned * self.delay * HZ // (INTERVAL * 10)
        )
        before = sum(self.fifo)
        correction = want - flight - (before if self.planned else 0)
        cps = (1 if correction >= 0 else -1) * (abs(correction) // n)
        self.fifo = deque(x + cps for x in self.fifo)
        current = self.fifo.popleft()
        self.fifo.append(0)
        request = min(limit, max(0, returned + current))
        return want, before, cps, current, request


def simulate(
    *,
    mode="fixed",
    paced=True,
    steps=4,
    fill=2048,
    delay=1,
    planned=True,
    cap=32,
    members=(96, 96),
    depth=31,
    stall=None,
):
    """Fixed dose. stall=(begin_us,end_us) freezes service of the last member."""
    if mode not in ("open", "fixed", "dynamic") or depth < 1 or len(members) != 2:
        raise ValueError("invalid mode, queue or mirrors")
    if mode == "fixed" and not fill:
        raise ValueError("zero fill selects a dynamic target")
    if stall and not 0 <= stall[0] < stall[1]:
        raise ValueError("invalid stall")
    control = Controller(steps, 0 if mode == "dynamic" else fill, delay, planned)
    tick_rate = 2 * rate(cap)
    limit = tick_rate * INTERVAL // HZ
    if limit < UNIT:
        raise ValueError("below one block per interval")
    service = [ceildiv(BLOCK * SECOND, rate(x)) for x in members]
    queues = [deque(), deque(), deque()]  # members A, B, then logical completion
    tail = [0, 0]
    high = [0, 0, 0]
    events = []
    rows = []
    returned = offered = budget = credit = expired = 0
    activations = useful = empty = clipped = 0
    target = DOSE // UNIT
    for tick in range(60000):
        now = tick * TICK
        for i, q in enumerate(queues):
            while q and q[0] <= now:
                q.popleft()
                if i == 2:
                    returned += UNIT
        if not tick % INTERVAL:
            flight = len(queues[2]) * UNIT
            if mode == "open":
                want = before = cps = current = 0
                request = limit
            else:
                want, before, cps, current, request = control.step(
                    returned, flight, limit
                )
            # Carry sub-block sectors. Expire unused whole grants, never
            # credit them to the completion counter or bank them after a stall.
            expired += budget // UNIT * UNIT
            budget = budget % UNIT + request
            offered += request
            rows.append(
                [
                    now,
                    returned,
                    flight,
                    len(queues[0]) * UNIT,
                    len(queues[1]) * UNIT,
                    want,
                    before,
                    cps,
                    current,
                    request,
                ]
            )
            returned = 0
        if paced:
            credit = min(credit + tick_rate, tick_rate + UNIT * HZ - 1)
        if not paced and tick % INTERVAL:
            continue
        activations += 1
        if budget >= UNIT and len(queues[2]) == depth:
            clipped += 1
        start = len(events)
        while (
            budget >= UNIT
            and len(queues[2]) < depth
            and len(events) < target
            and (not paced or credit >= UNIT * HZ)
        ):
            budget -= UNIT
            if paced:
                credit -= UNIT * HZ
            for i, cost in enumerate(service):
                t = max(now, tail[i])
                end = t + cost
                if i == 1 and stall and t < stall[1] and end > stall[0]:
                    end = stall[1] + cost - max(0, stall[0] - t)
                tail[i] = end
                queues[i].append(end)
            done = max(tail)
            queues[2].append(done)
            events.append([now, done, BLOCK])
        if len(events) > start:
            useful += 1
        else:
            empty += 1
        high = [max(v, len(q) * UNIT) for v, q in zip(high, queues, strict=True)]
        if len(events) == target:
            break
    else:
        raise RuntimeError("no finite progress in model domain")
    duration = max(tail)
    if (
        offered != DOSE + budget + expired
        or sum(r[1] for r in rows) + returned + len(queues[2]) * UNIT != DOSE
        or high[2] > depth * UNIT
        or any(e[1] > duration for e in events)
    ):
        raise ValueError("logical sector accounting failed")
    zero = [r for r in rows[1:] if not r[1]]
    summary = {
        "MiB_s": round(DOSE / 2048 * SECOND / duration, 5),
        "end_us": duration,
        "feedback_samples": len(rows),
        "activations": activations,
        "empty": empty,
        "useful": useful,
        "full_checks": clipped,
        "zero_returns": len(zero),
        "zero_with_flight": sum(bool(r[2]) for r in zero),
        "zero_with_request": sum(r[-1] > 0 for r in zero),
        "zero_request": sum(not r[-1] for r in rows),
        "total_variation": sum(abs(a[-1] - b[-1]) for a, b in pairwise(rows)),
        "expired_sectors": expired,
        "remaining_grant": budget,
        "high_sectors": high,
        "offered_sectors": offered,
        "logical_sectors": DOSE,
        "per_member_sectors": [DOSE, DOSE],
        "issue10_KiB": peak(events, TICK, 0),
        "done10_KiB": peak(events, TICK, 1),
        "done100_KiB": peak(events, TICK * INTERVAL, 1),
    }
    return {"events": events, "feedback": rows, "summary": summary}


def report():
    profiles = {
        "open": {"mode": "open"},
        "fixed": {},
        "dynamic": {"mode": "dynamic"},
        "omit": {"planned": False},
        "dynamic_omit": {"mode": "dynamic", "planned": False},
        "one": {"steps": 1},
        "long": {"steps": 20, "fill": 100},
        "delay10": {"steps": 20, "mode": "dynamic", "delay": 10},
    }
    loads = {
        "fast": {},
        "pause": {"stall": [1000000, 1500000]},
        "limited": {"members": [96, 24]},
        "deep": {"depth": 128},
        "low": {"cap": 8},
    }
    rows = []
    traces = {}
    for name, p in profiles.items():
        for label, l in loads.items():
            for paced in (False, True):
                trial = simulate(**p, **l, paced=paced)
                s = trial["summary"]
                rows.append([name, label, paced, *s.values()])
                if paced and label == "pause" and name in ("fixed", "dynamic", "omit"):
                    traces[name] = trial["feedback"][9:19]
    return {
        "schema": "sim08-drbd-v1",
        "profiles": profiles,
        "loads": loads,
        "columns": ["profile", "load", "paced", *s],
        "rows": rows,
        "sample_columns": [
            "us",
            "returned",
            "flight",
            "A",
            "B",
            "want",
            "planned",
            "cps",
            "corr",
            "request",
        ],
        "samples": traces,
    }
