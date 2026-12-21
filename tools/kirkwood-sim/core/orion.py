"""One Orion bank. Snapshot only at real dispatch on the shared CPU."""
from devices.irq import INTA, intx_snapshot, orion_snapshot
from core.clock import Slice

JOBS = {9: "sata.irq", 11: "mac.irq", 21: "sata_soc.irq"}
MASK = sum(1 << bit for bit in JOBS)


class Orion:
    def __init__(self, clock, counters, cost, handlers):
        self.clock, self.counters = clock, counters
        self.cost, self.handlers = cost, handlers
        self.visible = self.raw = 0
        self.versions = dict.fromkeys(JOBS, 0)
        self.busy = False

    def drive(self, bit, asserted):
        flag = 1 << bit
        if bool(self.raw & flag) == asserted:
            return
        self.versions[bit] += 1
        gen = self.versions[bit]
        if not asserted:
            self.raw &= ~flag
            self.visible &= ~flag
            return
        self.raw |= flag

        def settle():
            self.visible |= flag
            self.raise_irq()

        delay = self.cost["orion"] + (self.cost["bridge"] if bit == 9 else 0)
        self.clock.at(self.clock.now+delay, f"line.{bit}", settle, priority=40,
                      resource="orion", valid=lambda: self.versions[bit] == gen)

    def raise_irq(self):
        if not self.busy and self.visible:
            self.busy = True
            self.clock.submit("orion", "irq", self.enter)

    def enter(self):
        bits = orion_snapshot(self.visible, MASK)
        self.counters["irq_entries"] += 1
        self.clock.detail["snapshot"] = bits
        # The entire bank is drained before returning to softirq/task execution.
        def dispatch():
            if bits:
                self._next(bits)
            else:
                self._return()
        ns = self.cost["irq_entry"]
        return Slice(ns, ns, dispatch)

    def _next(self, bits):
        bit = bits[0]

        def handler():
            if bit == 9 and not intx_snapshot(INTA if self.raw & (1 << 9) else 0, INTA):
                self.counters["empty_bridge"] += 1
                ns, finish = 0, lambda: None
            else:
                ns, finish = self.handlers[bit]()

            def done():
                finish()
                if len(bits) > 1:
                    self._next(bits[1:])
                else:
                    self._return()
            return Slice(ns, ns, done)
        self.clock.submit(JOBS[bit], "irq", handler)

    def _return(self):
        self.busy = False
        self.raise_irq()
