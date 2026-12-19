"""One Gen-IIE HC, warm direct NCQ ports. Logical clock in synthetic microseconds."""
from dataclasses import dataclass, field

from devices.irq import Route

ERR, DONE, COAL, PCI_ERR = 1, 2, 1 << 8, 1 << 18
DMA, DEV, HC_COAL = 1, 1 << 8, 1 << 4
MASK32 = 0xffffffff


class Violation(ValueError):
    """Stop rather than silently accepting an invalid transition."""


def check(condition, reason):
    if not condition:
        raise Violation(reason)


def ring():
    return [None] * 32


@dataclass
class Port:
    req_in: int = 0
    req_out: int = 0
    rsp_in: int = 0
    rsp_out: int = 0
    requests: list = field(default_factory=ring)
    responses: list = field(default_factory=ring)
    tags: dict = field(default_factory=dict)
    fetched: set = field(default_factory=set)
    pending_error: set = field(default_factory=set)
    active: int = 0
    mode: str = "ncq"
    dirty: set = field(default_factory=set)
    barrier: frozenset = frozenset()
    completions: int = 0
    peak: int = 0


@dataclass(frozen=True)
class Request:
    ident: int
    tag: int
    start: int
    write: bool


class Controller:
    def __init__(self, kind="pcie", count=0, usecs=0, *, preserve_late=True):
        self.route = Route(kind)
        self.kind = kind
        self.preserve_late = preserve_late
        self.ports = [Port() for _ in range(4 if kind == "pcie" else 2)]
        self.count = min(count & MASK32, 255) if usecs else 0
        self.clks = min((usecs * 150) & MASK32, 0xffffff) if self.count else 0
        self.sw_mask = PCI_ERR | ((1 << (2 * len(self.ports))) - 1)
        if self.count:
            self.sw_mask |= COAL
        self.main = self.hc = self.last_ack = 0
        self.deadline = None
        self.pending = self.now = 0
        self.reads = self.writes = self.issue_locks = self.irq_locks = 0
        self.admin_locks = 0
        self.callbacks = self.restarts = self.stops = self.recoveries = 0
        self.issued = self.errors = self.flushes = self.persisted = 0
        self.retired = set()
        self.failed = set()
        self.batch = []
        self.depth = []
        self.latency = []
        self.wait = []
        self.work = []

    @property
    def hw_mask(self):
        return self.sw_mask & ~0xaa if self.sw_mask & COAL else self.sw_mask

    def _line(self):
        if self.main & self.hw_mask:
            self.route.assert_irq(self.now)
        else:
            self.route.release(self.now)

    def issue(self, p, tag, write=False):
        port = self.ports[p]
        check(port.mode in ("ncq", "idle"), "port blocked")
        check(0 <= tag < 31 and not port.active & (1 << tag), "unsafe tag")
        nxt = (port.req_in + 1) & 31
        check(nxt != port.req_out and port.requests[port.req_in] is None, "CRQB full")
        if port.mode == "idle":
            # Immediate restart, cached configuration, PMP support, no multiplier.
            led = int(self.kind == "soc" and not any(q.mode == "ncq" for q in self.ports))
            self.reads += 10 + led
            self.writes += 13 + led
            port.mode = "ncq"
            self.restarts += 1
            self.sw_mask |= DONE << (2*p)
        self.issued += 1
        self.issue_locks += 1
        req = Request(self.issued, tag, self.now, write)
        port.requests[port.req_in] = req
        port.req_in = nxt
        port.tags[tag] = req
        port.active |= 1 << tag
        self.depth.append(len(port.tags))
        port.peak = max(port.peak, len(port.tags))
        # Warm mv_qc_issue: writelfl(EDMA_REQ_Q_IN_PTR).
        self.reads += 1
        self.writes += 1
        return req.ident

    def fetch(self, p, limit=31):
        port = self.ports[p]
        while limit and port.req_out != port.req_in:
            req = port.requests[port.req_out]
            check(req is not None and port.tags.get(req.tag) is req, "invalid CRQB")
            port.fetched.add(req.ident)
            port.requests[port.req_out] = None
            port.req_out = (port.req_out + 1) & 31
            limit -= 1

    def post(self, p, tag, ok=True, *, ident=None):
        port = self.ports[p]
        req = port.tags.get(tag)
        check(req is not None and (ident is None or req.ident == ident), "stale tag")
        self.fetch(p)
        check(req.ident in port.fetched, "duplicate response")
        nxt = (port.rsp_in + 1) & 31
        check(nxt != port.rsp_out and port.responses[port.rsp_in] is None, "CRPB full")
        port.fetched.remove(req.ident)
        port.responses[port.rsp_in] = (req, ok, self.now)
        port.rsp_in = nxt
        self.main |= (DONE if ok else DONE | ERR) << (2*p)
        self.hc |= DMA << p
        if self.count:
            if not self.pending:
                self.deadline = self.now + (self.clks + 149) // 150
            self.pending += 1
            if self.pending >= self.count:
                self._coalesce()
        self._line()

    def _coalesce(self):
        self.main |= COAL
        self.hc |= HC_COAL
        self.deadline = None

    def expire(self):
        if self.deadline is not None and self.deadline <= self.now:
            self._coalesce()
            self._line()

    def _retire(self, p, req, success):
        port = self.ports[p]
        check(req.ident not in self.retired and port.tags.get(req.tag) is req,
              "duplicate or unowned completion")
        self.retired.add(req.ident)
        del port.tags[req.tag]
        port.active &= ~(1 << req.tag)
        if success:
            port.completions += 1
            self.latency.append(self.now - req.start)
            if req.write:
                port.dirty.add(req.ident)
        else:
            self.failed.add(req.ident)

    def _drain(self, p, hook):
        port = self.ports[p]
        end = port.rsp_in
        self.reads += 1
        if hook:
            hook("index", self, p)
        good = []
        n = 0
        while port.rsp_out != end:
            item = port.responses[port.rsp_out]
            check(item is not None, "missing response")
            req, ok, posted = item
            port.responses[port.rsp_out] = None
            port.rsp_out = (port.rsp_out + 1) & 31
            n += 1
            if ok:
                good.append(req)
                self.wait.append(self.now - posted)
            else:
                port.pending_error.add(req.ident)
        if n:
            # libata receives a mask, not a list in device completion order.
            for req in sorted(good, key=lambda x: x.tag):
                self._retire(p, req, True)
            self.reads += 1
            self.writes += 1
        return n

    def _freeze(self, p):
        """Conservative error policy: no success or replay for uncertain commands."""
        port = self.ports[p]
        for req in list(port.tags.values()):
            self._retire(p, req, False)
        port.requests, port.responses = ring(), ring()
        port.fetched.clear()
        port.pending_error.clear()
        port.req_out, port.rsp_out = port.req_in, port.rsp_in
        port.mode = "frozen"
        self.main &= ~(3 << (2*p))
        self.hc &= ~((DMA | DEV) << p)
        self.sw_mask &= ~(3 << (2*p))
        self.errors += 1

    def recover(self, p):
        port = self.ports[p]
        check(port.mode == "frozen" and not port.active, "bad recovery")
        port.mode = "idle"
        self.sw_mask |= ERR << (2*p)
        self.recoveries += 1

    def admin(self, p, command):
        port = self.ports[p]
        check(command in ("smart", "flush"), "unsupported command")
        check(port.mode in ("ncq", "idle") and not port.active, "admin before drain")
        self.admin_locks += 1
        stopping = port.mode == "ncq"
        led = int(stopping and self.kind == "soc" and
                  sum(q.mode == "ncq" for q in self.ports) == 1)
        self.reads += (9 if stopping else 4) + led
        self.writes += (7 if stopping else 3) + led
        self.stops += int(stopping)
        port.mode = command
        port.barrier = frozenset(port.dirty)
        self.main &= ~(DONE << (2*p))
        self.hc &= ~((DMA | DEV) << p)
        self.sw_mask &= ~(DONE << (2*p))  # ATA_FLAG_PIO_POLLING
        self._line()

    def finish_admin(self, p, ok=True):
        port = self.ports[p]
        check(port.mode in ("smart", "flush") and not port.active, "admin not pending")
        if not ok:
            self._freeze(p)
            return
        if port.mode == "flush":
            check(port.dirty == port.barrier, "flush crossed write")
            self.persisted += len(port.dirty)
            port.dirty.clear()
            self.flushes += 1
        port.mode = "idle"

    def irq(self, hook=None):
        """mv_interrupt / mv_host_intr. Optional deterministic race injection."""
        r, w = self.reads, self.writes
        self.irq_locks += 1
        self.reads += 1
        pending = self.main & self.sw_mask
        if not pending or self.main == MASK32:
            return False
        if pending & PCI_ERR and self.kind == "pcie":
            self.main &= ~PCI_ERR
            for p in range(len(self.ports)):
                self._freeze(p)
            self._line()
            return True
        if not pending & 0x1ff:
            return False
        captured = self.pending
        if hook:
            hook("main", self, None)
        ack = HC_COAL if pending & COAL else 0
        for p in range(len(self.ports)):
            if pending & (3 << (2*p)):
                ack |= (DMA | DEV) << p
        self.last_ack = (~ack) & MASK32
        self.hc &= self.last_ack
        self.main &= ~pending
        self.reads += 1
        self.writes += 1
        if pending & COAL:
            # Test two *hypotheses* for arrivals between MAIN and HC ACK.
            self.pending = self.pending - captured if self.preserve_late else 0
            self.deadline = None
            if self.pending:
                self.deadline = self.now + (self.clks + 149) // 150
                if self.pending >= self.count:
                    self._coalesce()
        self._line()
        if hook:
            hook("ack", self, None)
        n = 0
        for p, port in enumerate(self.ports):
            cause = (pending >> (2*p)) & 3
            if cause & DONE and port.mode == "ncq":
                n += self._drain(p, hook)
            if cause & ERR:
                self._freeze(p)
        self.callbacks += 1
        self.batch.append(n)
        self.work.append((self.reads - r, self.writes - w, n))
        self._line()
        return True

    def verify(self):
        live = set()
        for port in self.ports:
            check(port.active == sum(1 << t for t in port.tags), "NCQ bitmap")
            owners = {r.ident for r in port.tags.values()}
            check(len(owners) == len(port.tags) and not live & owners, "tag ownership")
            live.update(owners)
            queued = [r.ident for r in port.requests if r is not None]
            ready = [entry[0].ident for entry in port.responses if entry is not None]
            check(len(queued) == (port.req_in - port.req_out) % 32, "CRQB distance")
            check(len(ready) == (port.rsp_in - port.rsp_out) % 32, "CRPB distance")
            states = queued + ready + list(port.fetched) + list(port.pending_error)
            check(len(states) == len(owners) and set(states) == owners, "lost or duplicate")
        check(not live & self.retired and len(live) + len(self.retired) == self.issued,
              "conservation")
        check(sum(p.completions for p in self.ports) + len(self.failed) == len(self.retired),
              "terminal counts")

    def quiet(self):
        return (not (self.main or self.hc or self.pending)
                and self.deadline is None and self.route.next_us() is None
                and all(not p.active and p.mode in ("idle", "ncq") for p in self.ports))
