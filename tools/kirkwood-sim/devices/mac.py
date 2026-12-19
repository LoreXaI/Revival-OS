# SPDX-License-Identifier: GPL-3.0-or-later
"""One mv643xx port, one queue. Time and interrupt propagation live in the caller."""

TURN = 16
REFILL = 64
RX_SIZE = 128
CREDITS = (16, 32, 48, 64)


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("expected nonnegative integer count")
    return value


class Mac:
    def __init__(self, stage="r4", tx_credit=64, *, holes=0, tx_size=512):
        if stage not in ("r4", "c1", "c2", "c3") or tx_credit not in CREDITS:
            raise ValueError("unknown driver stage or TX credit")
        if _count(holes) > RX_SIZE or not _count(tx_size):
            raise ValueError("invalid ring occupancy")
        self.stage = stage
        self.tx_credit = _count(tx_credit)
        self.tx_size = tx_size
        self.holes = holes
        self.tx = self.rx = 0
        self.tx_drops = self.rx_drops = self._reported = 0
        self.raw_tx = self.raw_rx = self.ext = self.persistent = False
        self.work_tx = self.work_rx = False
        self.work_refill = bool(holes)
        self.masked = self.scheduled = self.missed = False
        self.oom = self.timer = self.stalled = False
        self.irq_entries = self.irq_handled = self.empty_ext = 0

    def state(self):
        """Driver-side state, without reading hardware or scanning descriptors."""
        return dict(work_tx=self.work_tx, work_rx=self.work_rx,
                    work_refill=self.work_refill, holes=self.holes,
                    oom=self.oom, scheduled=self.scheduled)

    def pending(self):
        """Simulator truth for conservation checks only."""
        return dict(tx=self.tx, rx=self.rx, holes=self.holes)

    @property
    def line(self):
        return not self.masked and (self.raw_tx or self.raw_rx or self.ext)

    def arrive(self, tx=0, rx=0, ext=False, *, persistent=False):
        """Inject a coalesced batch. EXT alone has no recognized extended bit."""
        _count(tx)
        _count(rx)
        admit_tx = min(tx, self.tx_size - self.tx)
        admit_rx = min(rx, RX_SIZE - self.rx - self.holes)
        self.tx += admit_tx
        self.rx += admit_rx
        self.tx_drops += tx - admit_tx
        self.rx_drops += rx - admit_rx
        self.raw_tx |= bool(admit_tx)
        self.raw_rx |= bool(admit_rx)
        self.persistent |= bool(persistent)
        self.ext |= bool(ext or persistent)

    def _collect(self):
        # The driver reads MAIN using the saved mask, even while delivery is off.
        if not (self.raw_rx or self.raw_tx or self.ext):
            return False
        self.empty_ext += int(self.ext and not self.raw_tx)
        self.work_tx |= self.raw_tx
        self.work_rx |= self.raw_rx
        self.raw_tx = self.raw_rx = False
        self.ext = self.persistent
        return True

    def _schedule(self):
        self.missed |= self.scheduled
        self.scheduled = True

    def irq(self):
        self.irq_entries += 1
        if not self._collect():
            return False
        self.irq_handled += 1
        self.masked = True
        self._schedule()
        return True

    def retry(self):
        """Deliver an armed OOM timer, ignoring a cancelled delivery."""
        if not self.timer:
            return False
        self.timer = False
        self._schedule()
        return True

    def poll(self, budget=64, *, fail_at=None, map_error_at=None):
        """One callback. Fault positions count attempted slots from one per poll."""
        _count(budget)
        for pos in (fail_at, map_error_at):
            if pos is not None and not _count(pos):
                raise ValueError("fault indices start at one")
        if not self.scheduled or self.stalled:
            raise RuntimeError("no runnable NAPI callback")
        drops = self.tx_drops + self.rx_drops
        delta = dict(tx=0, rx=0, refill=0, attempts=0, complete=0, completed=0,
                     rearm=0, drops=drops - self._reported, returned=0, stalled=0,
                     tx_calls=0, rx_calls=0, refill_calls=0, collections=0,
                     rx_ack=0, alloc_errors=0, map_errors=0)
        self._reported = drops
        self.oom = self.timer = False
        if not budget:
            return delta

        def refill(limit):
            delta["refill_calls"] += 1
            for _ in range(limit):
                if not self.holes:
                    self.work_refill = False
                    break
                delta["attempts"] += 1
                if delta["attempts"] in (fail_at, map_error_at):
                    # Safety divergence from r4: a failed map also prevents DMA.
                    key = "alloc_errors" if delta["attempts"] == fail_at else "map_errors"
                    delta[key] += 1
                    self.oom = True
                    break
                self.holes -= 1
                delta["refill"] += 1

        debt = self.holes
        separate_tx = self.stage != "r4"
        separate_refill = self.stage in ("c2", "c3")
        charged = 0
        while charged < budget:
            quota = min(TURN, budget - charged)
            if self.work_tx and (not separate_tx or delta["tx"] < self.tx_credit):
                if separate_tx:
                    quota = min(TURN, self.tx_credit - delta["tx"])
                done = min(quota, self.tx)
                self.tx -= done
                self.work_tx = done == quota
                delta["tx_calls"] += 1
                delta["tx"] += done
            elif self.work_rx:
                done = min(quota, self.rx)
                self.rx -= done
                self.holes += done
                self.work_rx = done == quota
                self.work_refill |= bool(done)
                delta["rx_calls"] += 1
                delta["rx"] += done
            elif (self.work_refill and not self.oom
                  and (not separate_refill or delta["attempts"] < REFILL)):
                refill(min(TURN, REFILL - delta["attempts"]) if separate_refill else quota)
            elif self.work_tx or (self.work_refill and not self.oom):
                # Exhausted credit returns a full budget *before* rereading MAIN.
                delta["returned"] = budget
                return delta
            else:
                delta["collections"] += 1
                delta["rx_ack"] += int(self.raw_rx)
                if not self._collect():
                    break
                if self.persistent and not self.work_tx and not self.work_rx:
                    # The next collect would repeat forever inside this callback.
                    self.stalled = True
                    delta["stalled"] = 1
                    return delta
            charged = delta["rx"]
            if not separate_tx:
                charged += delta["tx"]
            if not separate_refill:
                charged += delta["refill"]

        if charged == budget and separate_refill:
            limit = REFILL
            if self.stage == "c3" and delta["rx"]:
                limit += min(TURN, debt)
            while self.work_refill and not self.oom and delta["attempts"] < limit:
                refill(min(TURN, limit - delta["attempts"]))

        delta["returned"] = charged
        if charged < budget:
            self.timer = self.oom
            delta["complete"] = 1
            delta["completed"] = int(not self.missed)
            self.scheduled, self.missed = self.missed, False
            # Stock driver rearms even on refused completion (NAPI MISSED).
            self.masked = False
            delta["rearm"] = 1
        return delta
