"""Causal host-only C2 experiments. Decisions affect the next poll only."""
from ml02.engine import BASE, GRID


NAMES = ("tail", "pace", "debt", "slice")
IDLE_NS = 2_000_000
SLICE_NS = 128_000


class Policy:
    """One instance per trace. Retain O(1) state, never inspect a live ring."""

    def __init__(self, name):
        if name not in NAMES:
            raise ValueError("unknown NAPI policy")
        self.name = name
        self.observed = self.checks = self.changes = self.fallbacks = 0
        self._cursor = self._now = self._end = self._cooldown = 0
        self._reset()

    def _reset(self):
        self._score = 0
        self._proposal = BASE

    def _next(self, tx, rx, owed, more, elapsed, period):
        old = self._proposal
        if self.name == "tail":
            # Single extension for the immediate repoll. No persistent boost.
            if (old == BASE and more and tx == 64 and rx <= 16 and
                    not owed and elapsed <= SLICE_NS // 2):
                return (128, 64, 64)
        elif self.name == "pace":
            # Leaky integer pressure, measured in polls. No division in rate test.
            fast = tx >= 48 and tx * 1_000_000 >= 64 * period
            self._score = max(0, min(4, self._score + (1 if fast else -1)))
            if owed or rx >= 48 or elapsed >= SLICE_NS:
                self._score = 0
            if self._score >= 3 or (self._score >= 2 and old[0] == 96):
                return (96, 64, 64)
        elif self.name == "debt":
            # Preserve the RX budget until at least 1/4 of slots need refill.
            if owed >= 32:
                return (64, 32, 128)
            if owed:
                return (64, 64, 96)
        elif self.name == "slice":
            # Elapsed time includes IRQ overlap. Control is retrospective.
            if owed:
                return (64, 64, 96)
            if elapsed >= SLICE_NS or (old[1] < 64 and elapsed >= SLICE_NS // 2):
                return (64, 32, 64) if rx >= 32 else (32, 48, 64)
        return BASE

    def __call__(self, decisions, now_ns, credits):
        if now_ns < self._now or len(decisions) < self._cursor or credits not in GRID:
            raise ValueError("invalid input to online controller")
        self._now = now_ns
        while self._cursor < len(decisions):
            row = decisions[self._cursor]
            end = row["end_ns"]
            if end is None or end > now_ns:
                break
            start = row["time_ns"]
            if not self._end <= start <= end:
                raise ValueError("overlapping or reversed callbacks")
            if start - self._end >= IDLE_NS:
                self._reset()
            period = end - self._end
            self._cursor += 1
            self._end = end
            self.observed += 1
            state, work = row["state"], row["delta"]
            if (state["oom"] or work["alloc_errors"] or work["map_errors"] or
                    work["drops"] or work["stalled"]):
                self._reset()
                self._cooldown = 2
                self.fallbacks += 1
                continue
            if self._cooldown:
                self._cooldown -= 1
                continue
            tx, rx, refill = work["tx"], work["rx"], work["refill"]
            owed = state["holes"] + rx - refill
            if not (0 <= tx <= 128 and 0 <= rx <= 64 and
                    0 <= refill <= 128 and 0 <= owed <= 128):
                raise ValueError("impossible completed work")
            self.checks += 1
            self._proposal = self._next(tx, rx, owed, work["returned"] == 64,
                                        end - start, period)
        if now_ns - self._end >= IDLE_NS:
            self._reset()
        self.changes += int(self._proposal != credits)
        return self._proposal


def make(name):
    return Policy(name)
