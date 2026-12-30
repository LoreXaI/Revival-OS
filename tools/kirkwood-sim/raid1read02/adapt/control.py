# SPDX-License-Identifier: GPL-3.0-or-later
"""Controller receives only past progress, declared class and current constraints."""
from dataclasses import dataclass

from raid1read.mech.model import M, MS, SECOND

STEP = 128
REGION = 4 * M
FIXED = {"REF": STEP, "GLOBAL512": 512, "GLOBAL1024": M,
         "SINGLE4": REGION, "SINGLE8": 8 * M,
         "COOP4": REGION, "COOP8": 8 * M}
STATIC = {**FIXED, "PIN512": 512}
POLICIES = (*STATIC, "STREAM", "SEQUENTIAL", "RATE", "DEVICE", "PRESSURE",
            "HYBRID", "NO_PROBE", "NO_HYST", "NO_COOP", "PIN", "BATCH")


@dataclass(frozen=True)
class Bounds:
    per_stream: int = 32 * M
    total: int = 32 * M
    cooperate: int = 1
    cut: int = 0

    def __post_init__(self):
        if any(type(x) is not int for x in vars(self).values()):
            raise ValueError("integer limits")
        if (min(self.per_stream, self.total) < STEP or self.cooperate not in (0, 1)
                or self.cut not in (0, 1)):
            raise ValueError("invalid limits")


@dataclass
class Control:
    name: str
    size: int
    ssd: bool = False
    target_ms: int = 32
    last: int = 0
    run: int = 0
    high: int = 0
    low: int = 0
    boosted: bool = False
    raw: int = STEP

    def __post_init__(self):
        if self.name not in POLICIES or self.target_ms < 1:
            raise ValueError("controller")

    def reset(self, now):
        self.last = now
        self.run = self.high = self.low = 0
        self.raw = STEP
        self.boosted = False

    def tick(self, now, starved):
        """One completed MiB. Estimate without consulting future disk or reader rates."""
        elapsed = now - self.last
        if elapsed <= 0 or not 0 <= starved <= elapsed:
            raise ValueError("sample")
        self.last = now
        self.run += M
        denom = elapsed * STEP
        self.raw = max(STEP, (M * self.target_ms * MS + denom - 1) // denom * STEP)
        if self.run < 16 * M or self.size < 32 * M:
            return
        # Probe under starvation even if V*T is held down by storage.
        demand = 10 * starved >= elapsed or SECOND >= 90 * elapsed
        self.high = self.high + 1 if demand else 0
        self.low = self.low + 1 if not demand else 0
        if self.high >= (1 if self.name == "NO_HYST" else 2):
            self.boosted = True
        elif self.low >= (1 if self.name == "NO_HYST" else 4):
            self.boosted = False

    def choose(self, bounds, contention):
        p = self.name
        dual = p in ("COOP4", "COOP8")
        if p in STATIC:
            goal = STATIC[p]
        elif self.run < 16 * M or self.size < 32 * M:
            goal = STEP
        elif p in ("STREAM", "SEQUENTIAL"):
            goal = M if p == "STREAM" else 2 * STEP
        elif p == "RATE":
            goal = self.raw
            dual = True
        elif p == "DEVICE":
            goal = 512 if self.ssd else 8 * M
            dual = not self.ssd
        elif contention:
            goal = M if p == "BATCH" else STEP
        elif p == "PRESSURE":
            goal, dual = 8 * M, True
        elif self.ssd:
            goal = 512
        else:
            probe = self.boosted and p != "NO_PROBE"
            goal = max(self.raw, 8 * M if probe else STEP)
            dual = p != "NO_COOP"
        cap = min(goal, bounds.per_stream, bounds.total)
        if bounds.cut:
            cap = STEP
        return cap, bool(dual and bounds.cooperate and cap >= REGION)
