"""R4, R4C. Follow the Linux 6.12.119 frag_page bias, not independent half-page tokens."""
from collections import Counter
from model.pages import Buffer, Queue, PAGE, counters

HALF = 2048
BIAS = (1 << 30) - 1  # LONG_MAX >> 1 on ARM32
EXTRA = ("fragment_get fragment_put bias_drain bias_recycle last_return "
         "first_half second_half sync_cpu_bytes sync_dev_bytes "
         "pp_atomic_sub pp_last_fast pp_bias_reset").split()


def stats():
    c = counters()
    c.update(dict.fromkeys(EXTRA, 0))
    return c


def bytes_synced(c):
    c["sync_cpu_bytes"] = HALF*c["sync_cpu"]
    c["sync_dev_bytes"] = PAGE*c["sync_dev"]
    return c


class Pair:
    """One generation. slots counts published halves, mask covers only live halves."""
    __slots__ = ("page", "generation", "slots", "mask", "refs", "stack")

    def __init__(self, page):
        if not page.mapped or page.refs != 1 or page.where != "local":
            raise RuntimeError("unavailable page")
        page.uses += 1
        page.where = "split"
        self.page, self.generation = page, page.uses
        self.slots = self.mask = self.stack = 0
        self.refs = BIAS

    def unref(self, n, c):
        # page_pool_unref_netmem. Single-thread serialisation excludes racing decrements.
        if self.refs < n or n < 1:
            raise RuntimeError("fragment reference underflow")
        if self.refs == n:
            c["pp_last_fast"] += 1
            if n != 1:
                c["pp_bias_reset"] += 1
            self.refs = 1  # the helper returns zero but retains a whole-page reference
            return True
        c["pp_atomic_sub"] += 1
        self.refs -= n
        return False


class Head(Buffer):
    """Logical lease. The only DMA mapping lives on pair.page."""
    __slots__ = ("pair", "offset")

    def __init__(self, pair):
        super().__init__()
        self.pair = pair
        self.offset = pair.slots*HALF
        pair.mask |= 1 << pair.slots
        pair.slots += 1
        self.mapped, self.where, self.refs = True, "dma", 1
        self.check()

    def check(self):
        p = self.pair
        if not (p.page.mapped and self.mapped and p.page.uses == p.generation and
                self.offset in (0, HALF) and p.mask & (1 << (self.offset//HALF))):
            raise RuntimeError("retired generation or duplicate half")

    def windows(self):
        # Relative byte ranges within the mapping. DMA includes alignment and FCS.
        base = self.offset
        return (base, base+HALF), (base+32, base+32+1536), (base+HALF-256, base+HALF)


class Split(Queue):
    """Share the exact R2/R3 bulk, ptr_ring, allocator, skb and clone event paths."""
    def __init__(self, *args):
        super().__init__(*args)
        if not self.persistent or self.napi_local:
            raise ValueError("R4 requires persistent DMA and no automatic direct recycling")
        self.c = stats()
        self.pairs = set()
        self.biased = None
        self.leases = self.peak_leases = self.stack_pages = self.stack_area = 0
        self.peak_stack_pages = self.peak_stranded = 0
        self.singletons = 0

    def release_bias(self, closing=False):
        pair = self.biased
        self.biased = None
        self.c["bias_drain"] += 1
        if not pair.unref(BIAS-pair.slots, self.c):
            if closing or pair.refs != pair.mask.bit_count():
                raise RuntimeError("drain with orphaned reference")
            return None
        page = self.whole(pair)
        if closing:  # page_pool_free_frag bypasses recycling and device sync
            page.refs = 0
            self.dispose(page)
            return None
        self.return_no += 1
        if self.reject_every and self.return_no % self.reject_every == 0:
            self.c["rejected"] += 1
            page.refs = 0
            self.dispose(page)
            return None
        self.c["bias_recycle"] += 1
        self.c["sync_dev"] += 1
        self.c["reused"] += 1
        return page

    def whole(self, pair):
        if pair.mask or pair.stack or pair.refs != 1 or self.biased is pair:
            raise RuntimeError("early page recycle")
        self.pairs.remove(pair)
        pair.page.where = "local"
        return pair.page

    def get(self):
        pair = self.biased
        if pair is None or pair.slots == 2:
            page = self.release_bias() if pair else None
            if page is None:
                page = self.pool_get()
            if page is None:
                return None
            self.biased = pair = Pair(page)
            self.pairs.add(pair)
        self.singletons += 1 if not pair.mask else -1
        self.c["first_half" if pair.slots == 0 else "second_half"] += 1
        self.c["fragment_get"] += 1
        self.leases += 1
        return Head(pair)

    def put(self, b, direct):
        if not isinstance(b, Head):
            if b.block is None:
                raise RuntimeError("whole page on half return path")
            return super().put(b, direct)
        b.check()
        if b.refs or b.where not in ("cpu", "stack"):
            raise RuntimeError("live skb on return")
        pair = b.pair
        if b.where == "stack":
            pair.stack -= 1
            self.stack_pages -= int(pair.stack == 0)
        self.c["fragment_put"] += 1
        self.leases -= 1
        b.mapped, b.where = False, "returned"
        pair.mask ^= 1 << (b.offset//HALF)
        self.singletons += 1 if pair.mask else -1
        if pair.unref(1, self.c):
            self.c["last_return"] += 1
            page = self.whole(pair)
            page.where, page.refs = "cpu", 0
            super().put(page, direct)

    def fill(self, n):
        for _ in range(n):
            self.c["attempts"] += 1
            self.alloc_no += 1
            b = None if self.alloc_no == self.fail_alloc_at else self.get()
            if b is None:
                self.c["failures"] += 1
                self.record()
                break
            self.c["publish"] += 1
            self.ring.append(b)
            self.record()
        self.max_deficit = max(self.max_deficit, self.target-len(self.ring))

    def receive(self, packet):
        if len(packet) == 5 and packet[4]:
            raise ValueError("external get_page after skb release is outside R4")
        b = self.ring[0] if self.ring else None
        if b:
            b.check()
        super().receive(packet)
        if b and b.where == "stack":
            pair = b.pair
            self.stack_pages += int(pair.stack == 0)
            pair.stack += 1
            self.peak_stack_pages = max(self.peak_stack_pages, self.stack_pages)

    def advance(self, t):
        self.stack_area += self.stack_pages*(t-self.now)
        super().advance(t)

    def record(self):
        ptr = self.ready.count
        current = len(self.cache) + ptr + len(self.pairs)
        if not (current == self.mapped == len(self.live)-self.frags and
                self.leases == len(self.ring)+self.held_pool and
                self.skb_refs == self.held+self.pending_clones and
                self.held == self.held_pool+self.frags and
                self.mapped+len(self.blocks) == self.data_pages <= self.limit):
            raise RuntimeError("page or skb accounting")
        if self.audit:
            self.check()
        self.cache_peak = max(self.cache_peak, len(self.cache))
        self.ptr_peak = max(self.ptr_peak, ptr)
        self.peak_pages = max(self.peak_pages, self.data_pages)
        self.peak_bytes = max(self.peak_bytes, self.usage())
        self.peak_refs = max(self.peak_refs, len(self.live)+self.pending_clones)
        self.peak_mapped = max(self.peak_mapped, self.mapped)
        self.peak_frags = max(self.peak_frags, self.frags)
        self.peak_leases = max(self.peak_leases, self.leases)
        # Exclude an unissued second half because it is still allocatable.
        available = int(bool(self.biased and self.biased.slots == 1 and self.biased.mask))
        self.peak_stranded = max(self.peak_stranded, self.singletons-available)

    def check(self):
        q = self.ready
        pages = list(self.cache) + [q.items[(q.head+i)%q.size] for i in range(q.count)]
        for i, b in enumerate(pages):
            if b.where != ("local" if i < len(self.cache) else "remote") or b.refs != 1:
                raise RuntimeError("ptr_ring ownership")
        masks = Counter()
        for pair in self.pairs:
            pages.append(pair.page)
            expected = pair.mask.bit_count() + (BIAS-pair.slots if pair is self.biased else 0)
            if (pair.page.where != "split" or pair.page.refs != 1 or pair.refs != expected or
                    not 1 <= pair.slots <= 2 or not (pair is self.biased or pair.mask)):
                raise RuntimeError("bias invariant")
        if self.biased and self.biased not in self.pairs:
            raise RuntimeError("lost current fragment page")
        if self.singletons != sum(p.mask in (1, 2) for p in self.pairs):
            raise RuntimeError("singleton count")
        if any(not p.mapped for p in pages) or len(pages) != self.mapped:
            raise RuntimeError("lost mapping")
        tokens = [e[-1] for e in self.events if e[2] == "last"]
        if sum(b.refs-1 for b in tokens) != self.pending_clones or len(tokens) != self.held:
            raise RuntimeError("clone accounting")
        blocks = Counter()
        for i, b in enumerate(tokens+list(self.ring)):
            if b.where != ("stack" if i < len(tokens) else "dma"):
                raise RuntimeError("head ownership")
            if isinstance(b, Head):
                b.check()
                bit = 1 << (b.offset//HALF)
                if b.pair not in self.pairs or masks[b.pair] & bit:
                    raise RuntimeError("duplicate DMA region")
                masks[b.pair] |= bit
            else:
                pages.append(b)
                blocks[b.block] += 1
        if any(masks[p] != p.mask for p in self.pairs):
            raise RuntimeError("lost half")
        if (set(pages) != self.live or len(pages) != len(self.live) or
                any(blocks[b] != b.refs for b in self.blocks)):
            raise RuntimeError("duplicate allocation or missing reference")

    def shutdown(self):
        while self.ring:
            b = self.ring.pop()
            self.c["sync_cpu"] += 1
            b.where, b.refs = "cpu", 0
            self.put(b, False)
        if self.biased:
            self.release_bias(closing=True)
        if self.pairs or self.leases or self.stack_pages or self.singletons:
            raise RuntimeError("unreleased page")
        super().shutdown()


def simulate(batches, variant, capacity=64, *, ring=128, copybreak=0, persistent=True,
             budget_pages=None, horizon_ns=None, audit=False, napi_local=False,
             bulk_limit=64, reject_every=0, fail_map_at=0, fail_alloc_at=0,
             copy_fail_at=0, order=3):
    """Same fixed arrivals and cost domains as model.simulate. R4C requires a threshold."""
    if not ((variant == "R4" and copybreak == 0) or
            (variant == "R4C" and 64 <= copybreak <= 512)):
        raise ValueError("use R4 without copy or R4C with copybreak 64..512")
    q = Split("R3" if copybreak else "R2", capacity, ring, copybreak, persistent,
              budget_pages, audit, napi_local, bulk_limit, reject_every, fail_map_at,
              fail_alloc_at, copy_fail_at, order)
    q.fill(ring)
    init = bytes_synced(q.c)
    q.c = outside = stats()
    polls = []
    for t, packets in batches:
        if t < q.now or len(packets) > 64:
            raise ValueError("arrival order or RX budget")
        q.expire(t)
        q.c = stats()
        for packet in packets:
            q.receive(packet)
        q.expire(t)
        q.fill(min(64, ring-len(q.ring)))
        polls.append(bytes_synced(q.c))
        q.c = outside
    horizon = q.now if horizon_ns is None else horizon_ns
    if horizon < q.now:
        raise ValueError("observation ends before last poll")
    q.expire(horizon)
    bytes_synced(outside)
    counts = {k:outside[k]+sum(c[k] for c in polls) for k in outside}
    if counts["packets"]+counts["drops"] != q.offer:
        raise RuntimeError("packet accounting")
    end = dict(end_held=q.held, end_pages=q.data_pages, end_bytes=q.usage(),
               end_detached=0, peak_detached=0, end_mapped=q.mapped, end_ring=len(q.ring),
               end_clones=q.pending_clones, end_cache=len(q.cache), end_ptr=q.ready.count,
               end_refs=len(q.live)+q.pending_clones, end_fragments=q.frags,
               end_leases=q.leases, end_stack_pages=q.stack_pages, end_singletons=q.singletons)
    area, pool_area, unique = q.held_integral, q.page_integral, q.stack_area
    q.c = after = stats()
    q.expire(None)
    bytes_synced(after)
    if q.held_integral != q.hold_total or q.page_integral != q.page_lifetime:
        raise RuntimeError("occupancy integral")
    if not (q.stack_area <= q.page_integral <= 2*q.stack_area):
        raise RuntimeError("shared page interval")
    life = dict(horizon_ns=horizon, area_ns=area, tail_ns=q.held_integral-area,
                offered_hold_ns=q.hold_total, visits=q.page_visits, pool_area_ns=pool_area,
                pool_tail_ns=q.page_integral-pool_area, pool_hold_ns=q.page_lifetime,
                avg_pool_in_stack=pool_area/horizon if horizon else None,
                rate_times_lifetime=q.page_lifetime/horizon if horizon else None,
                unique_page_area_ns=unique, unique_page_tail_ns=q.stack_area-unique)
    rest = dict(rest_bytes=q.usage(), rest_pages=q.data_pages, rest_mapped=q.mapped,
                rest_ring=len(q.ring), rest_cache=len(q.cache), rest_ptr=q.ready.count)
    q.c = cleanup = stats()
    q.shutdown()
    bytes_synced(cleanup)
    ops = (init, counts, after, cleanup)
    def total(k):
        return sum(c[k] for c in ops)
    if (total("map")-total("map_errors") != total("unmap") or total("alloc") != total("free") or
            total("fragment_get") != total("fragment_put") or
            total("fragment_get") != total("publish") or
            total("fragment_get") != total("sync_cpu") or
            total("first_half") != total("bias_drain") or
            total("fragment_get")+total("bias_drain") != total("pp_atomic_sub")+total("pp_last_fast")):
        raise RuntimeError("lifetime accounting")
    return dict(counts=counts, polls=polls, init=init, outside=outside, after=after,
                cleanup=cleanup, peak_bytes=q.peak_bytes, peak_pages=q.peak_pages,
                peak_refs=q.peak_refs, peak_mapped=q.peak_mapped, peak_frags=q.peak_frags,
                drained=True, max_deficit=q.max_deficit, cache_peak=q.cache_peak,
                ptr_peak=q.ptr_peak, peak_leases=q.peak_leases, peak_stranded=q.peak_stranded,
                peak_stack_pages=q.peak_stack_pages, little=life, **end, **rest)
