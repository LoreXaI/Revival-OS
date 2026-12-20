"""Accounting on a frozen event stream. No feedback into the CPU clock."""
from heapq import heappop, heappush


def recycling(events, hold_ns, reserve):
    """Streaming DMA page tokens released after a simulated consumer lifetime.

    Ready pages are part of a bounded reserve. The 128 initial slots are
    outside that reserve. Times here are aggregate end-of-step observations.
    """
    if hold_ns < 0 or reserve < 0:
        raise ValueError("negative lifetime or capacity")
    busy = []
    stock = peak = discarded = loaned = reused = fresh = failed = 0
    last = -1
    for stamp, kind, n in events:
        if stamp < last or n < 0:
            raise ValueError("bad transfer")
        last = stamp
        while busy and busy[0][0] <= stamp:
            _, pages = heappop(busy)
            loaned -= pages
            room = min(reserve-stock,pages)
            stock += room
            discarded += pages-room
        if kind == "receive":
            loaned += n
            heappush(busy,(stamp+hold_ns,n))
        elif kind == "publish":
            take = min(stock,n)
            stock -= take
            reused += take
            fresh += n-take
        elif kind == "failure":
            failed += n
        else:
            raise ValueError("unknown token transition")
        peak = max(peak,stock+loaned)
    received = sum(n for _,kind,n in events if kind=="receive")
    if stock+discarded+reused+loaned!=received:
        raise RuntimeError("page ownership")
    return dict(reused=reused, fresh=fresh, failed=failed, peak_off_ring=peak,
                held_at_last_event=loaned, available=stock, evicted=discarded)
