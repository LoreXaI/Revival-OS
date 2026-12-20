"""Host-only selectors. Input is the completed K5 callback log, never a MAC."""
from dataclasses import dataclass

if __package__:
    from .engine import BASE
else:
    from engine import BASE

MS = 1_000_000
DWELL = 3
VOTES = 2


@dataclass(slots=True)
class Sample:
    count: int = 0
    tx: int = 0
    rx: int = 0
    refill: int = 0
    elapsed_ns: int = 0
    repolls: int = 0
    tx_flags: int = 0
    tx_pressure: int = 0
    tx_blocked: int = 0
    debt: int = 0
    debt_max: int = 0
    rx_peak: int = 0
    variation_tx: int = 0
    variation_rx: int = 0


def proposal(sample, credits):
    """High and low watermarks, in descriptor counts per callback."""
    if not sample.count:
        raise ValueError("empty sample")
    n = sample.count
    # When a larger credit clears the backlog, require residual activity
    # before retaining it. 'returned' tests NAPI ownership, not ring state.
    pressure = 2*sample.tx_pressure > n
    if credits[0] == 128 and sample.tx >= 48*n and 3*sample.tx_pressure >= n:
        pressure = True
    debt = sample.debt >= (1 if credits[2] == 128 else 16)
    # Only after exhausting 128 TX with previously signalled TX work.
    # Preserve the full RX allowance for busy RX or outstanding refill work.
    cap_rx = (pressure and credits[0] == 128 and 2*sample.tx_blocked > n
              and sample.rx_peak <= 16 and not sample.debt_max)
    return (128 if pressure else 64, 32 if cap_rx else 64, 128 if debt else 64)


class Selector:
    """One instance per replay. Decisions must be an append-only sequence."""
    def __init__(self, mode):
        if mode not in ("callback","window"):
            raise ValueError("mode must be callback or window")
        self.mode = mode
        self.checks = self.changes = self.fallbacks = self.observed = 0
        self.last = None
        self._cursor = self._now = self._end = 0
        self._previous = None
        self._bin = None
        self._sample = Sample()
        self._candidate = None
        self._streak = 0
        self._dwell = DWELL  # start in qualified BASE, no switch yet
        self._last_bin = None

    def _clear(self):
        self._candidate = None
        self._streak = 0

    def _check(self, credits):
        sample = self._sample
        if not sample.count:
            return credits
        if self.mode == "window":
            if self._last_bin is not None and self._bin != self._last_bin+1:
                self._clear()
            self._last_bin = self._bin
        self.checks += 1
        self.last = sample
        self._sample = Sample()
        self._dwell = min(DWELL, self._dwell+1)
        wanted = proposal(sample, credits)
        if wanted == credits:
            self._clear()
        elif wanted != self._candidate:
            self._candidate = wanted
            self._streak = 1
        else:
            self._streak += 1
            if self._streak >= VOTES and self._dwell >= DWELL:
                return wanted
        return credits

    def _record(self, state, delta, elapsed):
        s = self._sample
        tx, rx, refill = delta["tx"], delta["rx"], delta["refill"]
        debt = state["holes"] + rx - refill
        if min(tx,rx,refill,debt) < 0 or tx > 128 or rx > 64 or refill > 128 or debt > 128:
            raise ValueError("impossible service count")
        more = delta["returned"] == 64
        s.count += 1
        s.tx += tx
        s.rx += rx
        s.refill += refill
        s.elapsed_ns += elapsed
        s.repolls += int(more)
        s.tx_flags += int(state["work_tx"])
        s.tx_pressure += int(more and tx >= 64)
        s.tx_blocked += int(more and state["work_tx"] and tx == 128 and 0 < rx <= 16)
        s.debt = debt
        s.debt_max = max(debt,s.debt_max)
        s.rx_peak = max(rx,s.rx_peak)
        if self._previous is not None:
            s.variation_tx += abs(tx-self._previous[0])
            s.variation_rx += abs(rx-self._previous[1])
        self._previous = tx,rx

    def __call__(self, decisions, now_ns, credits):
        if now_ns < self._now or len(decisions) < self._cursor:
            raise ValueError("non-monotone replay or replaced callback history")
        self._now = now_ns
        fault = False
        choice = credits
        while self._cursor < len(decisions):
            row = decisions[self._cursor]
            end = row["end_ns"]
            # Do not dereference state or work for a partial or future slot.
            if end is None or end > now_ns:
                break
            if not self._end <= row["time_ns"] <= end:
                raise ValueError("overlapping or reversed callbacks")
            self._cursor += 1
            self._end = end
            self.observed += 1
            state, d = row["state"], row["delta"]
            if (state["oom"] or d["alloc_errors"] or d["map_errors"] or
                    d["stalled"] or d["drops"]):
                fault = True
            if fault:
                continue
            if self.mode == "window":
                # (k ms, (k+1) ms], with t=0 in the initial interval.
                bucket = max(0,end-1)//MS
                if self._bin is not None and self._bin != bucket:
                    choice = self._check(credits)
                self._bin = bucket
            self._record(state,d,end-row["time_ns"])
            if self.mode == "callback":
                choice = self._check(credits)
        if fault:
            self.fallbacks += 1
            self._sample = Sample()
            self.last = self._previous = self._bin = self._last_bin = None
            self._clear()
            self._dwell = 0
            choice = BASE
        elif self.mode == "window" and self._bin is not None and now_ns >= (self._bin+1)*MS:
            choice = self._check(credits)
        if choice != credits:
            self.changes += 1
            self._clear()
            self._dwell = 0
        return choice
