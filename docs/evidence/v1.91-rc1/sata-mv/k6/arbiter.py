"""Synthetic reserve-only interface. CPU and IRQ are always external."""
from typing import NamedTuple


class Receipt(NamedTuple):
    ready_ns: int
    owner: str
    size_bytes: int
    queue_ns: int
    bus_ns: int
    memory_ns: int
    dma_ns: int
    end_ns: int


# (bus ns, blocking memory ns, shared). These are sensitivity parameters.
COST = {"off": (0, 0, False), "none": (1024, 128, False),
        "low": (1024, 128, True), "high": (4096, 512, True)}
QUANTUM = 4096


class Arbiter:
    """FIFO by reservation order for equal timestamps. No CPU accounting.

    A blocking memory wait holds the same grant. The autonomous DMA tail can
    overlap other grants and the CPU. Input is external demand before DMA.
    """
    def __init__(self, profile="off"):
        if profile not in COST:
            raise ValueError("unknown arbitration profile")
        self.profile = profile
        self.free_ns = 0
        self.last_ns = 0

    def reserve(self, ready_ns, owner, size_bytes, dma_ns=0):
        if (any(type(x) is not int for x in (ready_ns, size_bytes, dma_ns)) or
                ready_ns < self.last_ns or size_bytes <= 0 or dma_ns < 0 or
                not isinstance(owner, str) or not owner):
            raise ValueError("ordered integer arrivals, positive bytes and owner required")
        self.last_ns = ready_ns
        bus, memory, shared = COST[self.profile]
        n = (size_bytes + QUANTUM - 1) // QUANTUM
        start = max(ready_ns, self.free_ns) if shared else ready_ns
        release = start + (bus + memory) * n
        if shared:
            self.free_ns = release
        return Receipt(ready_ns, owner, size_bytes, start - ready_ns,
                       bus * n, memory * n, dma_ns, release + dma_ns)
