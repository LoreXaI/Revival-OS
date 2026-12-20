"""MEM-01, fixed-arrival discrete events. No timing is inferred from packet counts."""
from collections import Counter, deque
from heapq import heappush, heappop

PAGE = 4096
CACHE = 128
REFILL = 64
SKB = 192  # 176, SLAB_HWCACHE_ALIGN 32
SHINFO = 248
POOL = 1024  # 752, rounded to kmalloc class
NODE = 320  # 300, deliberately rounded upward
FRAG_BYTES = 1568 + ((SHINFO + 31) & ~31)
KEYS = ("packets bytes drops alloc pages frag skb clones map unmap sync_cpu sync_dev "
        "publish copies copy_bytes local remote ring_full bulk failures reused attempts "
        "cache_get ring_get rejected free map_errors copy_fallback external").split()


def counters():
    return dict.fromkeys(KEYS, 0)


class Returns:
    """ptr_ring. Reclaim slots in batches, including wrap at non-power-of-two sizes."""
    __slots__ = ("items", "head", "tail", "producer", "batch", "count", "size")

    def __init__(self, size):
        if not 0 < size <= 16384:
            raise ValueError("explicit nonzero ptr_ring capacity required")
        self.items = [None] * size
        self.head = self.tail = self.producer = self.count = 0
        self.size = size
        self.batch = 16 if size >= 32 else 1  # 2 cache lines / 4-byte pointer

    def put(self, page):
        if self.items[self.producer] is not None:
            return False
        self.items[self.producer] = page
        self.producer = (self.producer + 1) % self.size
        self.count += 1
        return True

    def take(self):
        if not self.count:
            raise IndexError("empty")
        page = self.items[self.head]
        self.head += 1
        if self.head - self.tail >= self.batch or self.head == self.size:
            self.items[self.tail:self.head] = [None] * (self.head-self.tail)
            self.tail = self.head
        if self.head == self.size:
            self.head = self.tail = 0
        self.count -= 1
        return page


class Block:
    """One compound allocation. Logical references exclude the allocator's artificial bias."""
    __slots__ = ("pages", "used", "refs", "small")

    def __init__(self, pages, small):
        self.pages, self.small = pages, small
        self.used = self.refs = 0


class Buffer:
    """Either an entire native pool page, or a single fragment of a Block."""
    __slots__ = ("block", "where", "uses", "mapped", "refs")

    def __init__(self, block=None):
        self.block = block
        self.where = "new"
        self.uses = self.refs = 0
        self.mapped = False


class Queue:
    def __init__(self, variant, capacity, ring, copybreak, persistent, budget_pages,
                 audit, napi_local, bulk_limit, reject_every, fail_map_at, fail_alloc_at,
                 copy_fail_at, order):
        if variant not in ("R0", "R1", "R2", "R3"):
            raise ValueError("unknown variant")
        self.pool = variant in ("R2", "R3")
        if (not self.pool and capacity != 0) or not 1 <= ring <= 4096:
            raise ValueError("invalid capacity")
        if not 0 <= copybreak <= 512 or not 1 <= bulk_limit <= REFILL or order not in (0, 3):
            raise ValueError("invalid assumptions")
        self.capacity = capacity
        self.target = ring
        self.copybreak = copybreak if variant=="R3" else 0
        self.persistent = self.pool and persistent
        self.limit = budget_pages if budget_pages is not None else (1 << 60)
        if self.limit < 0:
            raise ValueError("negative page budget")
        self.audit, self.napi_local = audit, napi_local
        self.bulk_limit, self.reject_every = bulk_limit, reject_every
        self.fail_map_at, self.fail_alloc_at, self.copy_fail_at = fail_map_at, fail_alloc_at, copy_fail_at
        self.map_no = self.alloc_no = self.copy_no = self.return_no = 0
        self.order = order
        self.ring = deque()
        self.cache = []
        self.ready = Returns(capacity) if self.pool else None
        self.blocks = set()
        self.current = [None, None]
        self.live = set()
        self.events = []
        self.c = counters()
        self.cache_peak = self.ptr_peak = self.peak_pages = self.peak_bytes = self.peak_refs = 0
        self.peak_mapped = self.peak_frags = self.frags = self.data_pages = self.mapped = 0
        self.held = self.skb_refs = self.pending_clones = self.serial = self.now = 0
        self.detached = self.detached_pool = self.peak_detached = 0
        self.offer = self.max_deficit = self.held_integral = self.hold_total = 0
        self.page_integral = self.page_lifetime = self.page_visits = self.held_pool = 0
        self.born = {}
        # Common descriptor memory excluded. One pointer per slot on ARM32.
        self.meta = ring*4 + (POOL+max(32,1 << (capacity*4-1).bit_length()) if self.pool else 0)

    def usage(self):
        # Conservative logical metadata estimate, not the live SLUB footprint.
        nodes = 0
        if self.persistent and self.mapped:
            n = max(self.mapped,self.peak_mapped)+1  # model high-water mark with lowest-free IDs
            while n > 1:
                n = (n+63)//64
                nodes += n
        return self.data_pages*PAGE + self.skb_refs*SKB + self.meta + nodes*NODE

    def record(self):
        ptr = self.ready.count if self.pool else 0
        active = len(self.ring)+len(self.cache)+ptr+self.held+self.detached
        if (active!=len(self.live) or self.skb_refs!=self.held+self.pending_clones+
                (0 if self.pool else len(self.ring)) or self.mapped!=(
                    active-self.frags-self.detached_pool if self.persistent else len(self.ring)) or
                self.data_pages<0 or self.data_pages>self.limit):
            raise RuntimeError("buffer, reference, mapping or capacity mismatch")
        if self.audit:
            self.check()
        self.cache_peak = max(self.cache_peak,len(self.cache))
        self.ptr_peak = max(self.ptr_peak,ptr)
        self.peak_pages = max(self.peak_pages,self.data_pages)
        self.peak_bytes = max(self.peak_bytes,self.usage())
        self.peak_refs = max(self.peak_refs,active+self.pending_clones)
        self.peak_mapped = max(self.peak_mapped,self.mapped)
        self.peak_frags = max(self.peak_frags,self.frags)
        self.peak_detached = max(self.peak_detached,self.detached)

    def check(self):
        """Independent full identity audit. Retired ptr_ring tombstones own no references."""
        places = [("dma",self.ring), ("local",self.cache)]
        if self.ready:
            q = self.ready
            places.append(("remote",[q.items[(q.head+i)%q.size] for i in range(q.count)]))
        places.append(("stack",[item[-1] for item in self.events if item[2]=="last"]))
        places.append(("outside",[item[-1] for item in self.events if item[2]=="put"]))
        seen = set()
        for where, objects in places:
            for buf in objects:
                if buf.where != where or buf in seen or buf.refs != 1+int(buf.refs==2 and where=="stack"):
                    raise RuntimeError("ownership")
                seen.add(buf)
        if seen!=self.live or sum(buf.mapped for buf in seen)!=self.mapped:
            raise RuntimeError("lost DMA or allocation")
        if sum(buf.refs for buf in seen)!=len(seen)+self.pending_clones:
            raise RuntimeError("lost reference")
        blocks = Counter(b.block for b in seen if b.block is not None)
        if (sum(blocks.values())!=self.frags or not blocks.keys()<=self.blocks or
                any(blocks[x]!=x.refs for x in self.blocks)):
            raise RuntimeError("fragment reference")
        unique = len(seen)-self.frags+sum(b.pages for b in self.blocks)
        if unique!=self.data_pages or self.held_pool!=len(self.born):
            raise RuntimeError("double counting")

    def release_block(self,b):
        if b.refs:
            raise RuntimeError("block still leased")
        self.blocks.remove(b)
        self.data_pages -= b.pages
        self.c["free"] += 1

    def fragment(self,small=False):
        idx = int(small)
        b = self.current[idx]
        size = 1024 if small else FRAG_BYTES
        if b and b.used+size>b.pages*PAGE:
            if not b.refs and not small:
                b.used = 0  # page_frag allocator reuses its unreferenced current block
            else:
                self.current[idx] = b = None
        if b is None:
            available = self.limit-self.data_pages
            if available<1:
                return None
            pages = 1 if small or available<8 else 1<<self.order
            b = Block(pages,small)
            self.blocks.add(b)
            self.current[idx] = b
            self.c["alloc"] += 1
            self.c["pages"] += pages
            self.data_pages += pages
        b.used += size
        b.refs += 1
        if small and b.used==PAGE:
            # page_frag_alloc_1k hands out the last reference at the fourth slice.
            self.current[idx] = None
        self.frags += 1
        self.c["frag"] += 1
        token = Buffer(b)
        self.live.add(token)
        return token

    def map(self,buf):
        if buf.mapped:
            raise RuntimeError("double map")
        self.c["map"] += 1
        self.map_no += 1
        if self.map_no==self.fail_map_at:
            self.c["map_errors"] += 1
            return False
        buf.mapped = True
        self.mapped += 1
        if self.persistent:
            self.c["sync_dev"] += 1
        return True

    def unmap(self,buf):
        if not buf.mapped:
            raise RuntimeError("unmap absent mapping")
        self.c["unmap"] += 1
        buf.mapped = False
        self.mapped -= 1

    def dispose(self,buf):
        if buf.refs:
            raise RuntimeError("premature disposal")
        if buf.mapped:
            self.unmap(buf)
        self.live.remove(buf)
        buf.where = "released"
        b = buf.block
        if b is None:
            self.c["free"] += 1
            self.data_pages -= 1
        else:
            self.frags -= 1
            b.refs -= 1
            if b.refs==0 and b not in self.current:
                self.release_block(b)

    def pool_get(self):
        if not self.cache:
            if self.ready.count:
                count = min(self.ready.count,REFILL)
                self.c["ring_get"] += count
                for _ in range(count):
                    buf = self.ready.take()
                    if buf.where!="remote":
                        raise RuntimeError("stale return")
                    buf.where = "local"
                    self.cache.append(buf)
            else:
                self.c["bulk"] += 1
                n = min(self.bulk_limit,self.limit-self.data_pages)
                self.c["alloc"] += n
                self.c["pages"] += n
                self.data_pages += n
                for _ in range(n):
                    buf = Buffer()
                    self.live.add(buf)
                    if self.persistent and not self.map(buf):
                        self.dispose(buf)
                        continue
                    buf.where,buf.refs = "local",1
                    self.cache.append(buf)
            self.cache_peak = max(self.cache_peak,len(self.cache))
        if not self.cache:
            return None
        buf = self.cache.pop()
        if buf.where!="local" or buf.refs!=1:
            raise RuntimeError("premature reuse")
        self.c["cache_get"] += 1
        self.c["reused"] += int(buf.uses!=0)
        return buf

    def put(self,buf,direct):
        if buf.refs!=0 or buf.where not in ("cpu","stack"):
            raise RuntimeError("duplicate or premature return")
        if buf.block is not None:
            self.dispose(buf)
            return
        self.return_no += 1
        if self.reject_every and self.return_no%self.reject_every==0:
            self.c["rejected"] += 1
            self.dispose(buf)
            return
        if self.persistent:
            self.c["sync_dev"] += 1
        if direct and len(self.cache)<CACHE:
            self.c["local"] += 1
            self.cache.append(buf)
            buf.where = "local"
        elif self.ready.put(buf):
            self.c["remote"] += 1
            buf.where = "remote"
        else:
            self.c["ring_full"] += 1
            self.dispose(buf)
            return
        buf.refs = 1

    def fill(self,n):
        for _ in range(n):
            self.c["attempts"] += 1
            self.alloc_no += 1
            buf = None
            if self.alloc_no!=self.fail_alloc_at:
                buf = self.pool_get() if self.pool else self.fragment()
            if buf is not None and not self.pool:
                self.c["skb"] += 1
            if buf is not None and not self.persistent and not self.map(buf):
                buf.where,buf.refs = "cpu",0
                self.put(buf,False)  # transient PP failed DMA mapping, never publish
                buf = None
            if buf is None:
                self.c["failures"] += 1
                break
            if not buf.mapped or buf.where not in ("new","local"):
                raise RuntimeError("DMA without ownership")
            if not self.pool:
                self.skb_refs += 1
            buf.refs,buf.where = 1,"dma"
            buf.uses += 1
            self.c["publish"] += 1
            self.ring.append(buf)
            self.record()
        self.max_deficit = max(self.max_deficit,self.target-len(self.ring))

    def advance(self,t):
        self.held_integral += self.held*(t-self.now)
        self.page_integral += self.held_pool*(t-self.now)
        self.now = t

    def expire(self,t):
        while self.events and (t is None or self.events[0][0]<=t):
            when,_,kind,remote,extra,b = heappop(self.events)
            self.advance(when)
            if kind=="put":
                if b.where!="outside" or b.refs!=1 or b.mapped:
                    raise RuntimeError("detached page reused")
                b.refs = 0
                self.detached -= 1
                self.detached_pool -= int(b.block is None)
                self.dispose(b)
                self.record()
                continue
            if b.where!="stack" or b.refs != (1 if kind=="last" else 2):
                raise RuntimeError("premature reuse")
            b.refs -= 1
            self.skb_refs -= 1
            if kind=="last":
                self.held -= 1
                if b.block is None:
                    self.held_pool -= 1
                    self.page_lifetime += self.now-self.born.pop(b)
                self.c["external"] += int(remote)
                if extra:
                    # A different subsystem keeps one ordinary page reference beyond
                    # the last SKB. No page-pool recycling after detachment.
                    if b.block is None:
                        self.c["rejected"] += 1
                    if b.mapped:
                        self.unmap(b)
                    b.refs,b.where = 1,"outside"
                    self.detached += 1
                    self.detached_pool += int(b.block is None)
                    self.serial += 1
                    heappush(self.events,(when+extra,self.serial,"put",False,0,b))
                else:
                    self.put(b,self.napi_local and not remote)
            else:
                self.pending_clones -= 1
            self.record()
        if t is not None:
            self.advance(t)

    def receive(self,packet):
        if len(packet)==4:
            size,hold,remote,clone = packet
            extra = 0
        else:
            size,hold,remote,clone,extra = packet
        if not (14<=size<=1530 and hold>=0 and extra>=0 and clone in (0,1) and remote in (0,1)):
            raise ValueError("packet or lifetime")
        self.offer += 1
        if not self.ring:
            self.c["drops"] += 1
            return
        b = self.ring.popleft()
        if b.where!="dma" or not b.mapped or b.refs!=1:
            raise RuntimeError("invalid descriptor ownership")
        b.where = "cpu"
        if self.persistent:
            self.c["sync_cpu"] += 1
        else:
            self.unmap(b)
        self.c["packets"] += 1
        self.c["bytes"] += size
        if self.pool:
            self.skb_refs += 1
            self.c["skb"] += 1
        if size<=self.copybreak:
            self.copy_no += 1
            copy = None if self.copy_no==self.copy_fail_at else self.fragment(True)
            if copy:
                b.refs = 0
                self.put(b,True)
                b = copy
                self.c["copies"] += 1
                self.c["copy_bytes"] += size
            else:
                self.c["copy_fallback"] += 1
        b.where,b.refs = "stack",1+int(clone)
        self.held += 1
        self.hold_total += hold
        if b.block is None:
            self.held_pool += 1
            self.page_visits += 1
            self.born[b] = self.now
        if clone:
            self.c["clones"] += 1
            self.c["skb"] += 1
            self.skb_refs += 1
            self.pending_clones += 1
            self.serial += 1
            heappush(self.events,(self.now+hold//2,self.serial,"first",False,0,b))
        self.serial += 1
        heappush(self.events,(self.now+hold,self.serial,"last",remote,extra,b))
        self.record()

    def shutdown(self):
        if self.events or self.held or self.detached:
            raise RuntimeError("outstanding stack lease")
        while self.ring:
            b = self.ring.pop()
            b.where,b.refs = "cpu",0
            if self.persistent:
                self.c["sync_cpu"] += 1
            else:
                self.unmap(b)
            self.put(b,False)
            if not self.pool:
                self.skb_refs -= 1
        while self.cache:
            b = self.cache.pop()
            b.refs = 0
            self.dispose(b)
        while self.ready and self.ready.count:
            b = self.ready.take()
            b.refs = 0
            self.dispose(b)
        for b in self.current:
            if b:
                self.release_block(b)
        if (self.live or self.mapped or self.blocks or self.data_pages or self.skb_refs or
                self.frags or self.born or self.pending_clones):
            raise RuntimeError("failed drain")


def simulate(batches, variant, capacity, *, ring=128, copybreak=128, persistent=True,
             budget_pages=None, horizon_ns=None, audit=False, napi_local=False,
             bulk_limit=64, reject_every=0, fail_map_at=0, fail_alloc_at=0,
             copy_fail_at=0, order=3):
    """Fixed arrivals, one queue. Injections count from 1, including initial fill."""
    q = Queue(variant,capacity,ring,copybreak,persistent,budget_pages,audit,napi_local,
              bulk_limit,reject_every,fail_map_at,fail_alloc_at,copy_fail_at,order)
    q.fill(ring)
    init = q.c
    q.c = outside = counters()
    polls = []
    for t,packets in batches:
        if t<q.now or len(packets)>64:
            raise ValueError("arrival order or RX budget")
        q.expire(t)
        q.c = c = counters()
        for packet in packets:
            q.receive(packet)
        # Work with zero hold within a batch can be recycled before this refill.
        q.expire(t)
        q.fill(min(64,ring-len(q.ring)))
        polls.append(c)
        q.c = outside
    horizon = q.now if horizon_ns is None else horizon_ns
    if horizon<q.now:
        raise ValueError("observation ends before last poll")
    q.expire(horizon)
    counts = {k:outside[k]+sum(c[k] for c in polls) for k in KEYS}
    if counts["packets"]+counts["drops"]!=q.offer:
        raise RuntimeError("packet accounting")
    end = dict(end_held=q.held,end_pages=q.data_pages,end_bytes=q.usage(),
               end_detached=q.detached,peak_detached=q.peak_detached,
               end_mapped=q.mapped,end_ring=len(q.ring),end_clones=q.pending_clones,
               end_cache=len(q.cache),end_ptr=q.ready.count if q.pool else 0,end_refs=len(q.live)+q.pending_clones, end_fragments=q.frags)
    area = q.held_integral
    pool_area = q.page_integral
    q.c = after = counters()
    q.expire(None)
    if q.held_integral!=q.hold_total or q.page_integral!=q.page_lifetime:
        raise RuntimeError("occupancy integral")
    life = dict(horizon_ns=horizon,area_ns=area,tail_ns=q.held_integral-area,
                offered_hold_ns=q.hold_total,visits=q.page_visits,pool_area_ns=pool_area,
                pool_tail_ns=q.page_integral-pool_area,pool_hold_ns=q.page_lifetime,
                avg_pool_in_stack=pool_area/horizon if horizon else None,
                rate_times_lifetime=q.page_lifetime/horizon if horizon else None)
    rest = dict(rest_bytes=q.usage(),rest_pages=q.data_pages,rest_mapped=q.mapped,
                rest_ring=len(q.ring),rest_cache=len(q.cache),
                rest_ptr=q.ready.count if q.pool else 0)
    q.c = cleanup = counters()
    q.shutdown()
    ops = (init,counts,after,cleanup)
    if (sum(c["map"]-c["map_errors"]-c["unmap"] for c in ops) or
            sum(c["alloc"]-c["free"] for c in ops)):
        raise RuntimeError("lifetime accounting")
    return dict(counts=counts,polls=polls,init=init,outside=outside,after=after,cleanup=cleanup,
                peak_bytes=q.peak_bytes,peak_pages=q.peak_pages,peak_refs=q.peak_refs,
                peak_mapped=q.peak_mapped,peak_frags=q.peak_frags,drained=True,
                max_deficit=q.max_deficit,cache_peak=q.cache_peak,ptr_peak=q.ptr_peak,
                little=life,**end,**rest)
