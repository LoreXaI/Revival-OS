# SPDX-License-Identifier: GPL-3.0-or-later
"""Credit, ACK, ring and application service. Integer bytes and Ethernet slots.

The sender paces one frame per slot. Each accumulated ACK changes that sender's
future eligibility, including while the application reader cannot run.
"""
from collections import Counter, deque
from dataclasses import dataclass
from math import ceil

from sim07.network import MIB, MSS, WRITE
from sim07c.gro import FRAME
from sim07c.bridge import check

K = 1024
MS = 1_000_000
T0, T1 = 20*MS, 55*MS
PERIOD = ceil(250_000/FRAME)
RING, QUOTA = 128, 64


@dataclass(frozen=True)
class Case:
    name: str
    dose: int = 8*MIB
    flows: int = 1
    full: bool = False
    warm: bool = True
    queries: bool = True
    delay_us: int = 120     # one-way, each direction
    pause_ms: int = 0       # application unavailable at profile change
    block_us: int = 0       # unrelated CPU pulse every 8 ms during pressure
    read_extra: int = 0     # ns per KiB only during pressure
    slow: int = 0           # ns per KiB throughout
    ack_hold_us: int = 0
    defer_us: int = 0       # optional delayed ACK sensitivity branch
    holes: int = 0          # original frames lost at a fixed sequence number
    reordered: bool = False
    stale: bool = False
    target: bool = True
    phase_us: int = 0
    first_mss: int = 10
    rewrite: bool = True


def align(n, step):
    return ((n + step - 1)//step)*step


def opening(action, cwnd):
    # Passive, timestamps, initial socket space at ratio 1/2, mild memory.
    kind, n = action
    clamp = n*K if kind == 'W' else 1 << 30
    if kind == 'R':
        clamp = min(clamp, n*K)  # SO_RCVBUF request doubled, then payload fraction
    syn = min(65536, clamp)//MSS*MSS
    if kind == 'I':
        syn = min(syn, n*MSS)
    scale = max(0, min(4*MIB, clamp).bit_length()-16)
    return syn, scale, min(cwnd*MSS, syn)


class Flow:
    def __init__(self, case, action, size, read_cost):
        self.case, self.action, self.size, self.read_cost = case, action, size, read_cost
        self.cnt = Counter(growth=0, eligible=0, growth_branch=0, credit_blocked_slots=0, cwnd_blocked_slots=0)
        kind, n = action
        syn, scale, self.first = opening(action, case.first_mss)
        self.step = 1 << scale
        self.cwnd = 512*MSS if case.warm else case.first_mss*MSS
        self.space = 512*K if case.warm else 64*K
        if kind == 'R':
            self.space = n*K
        # W may be overwritten, but the negotiated scale cannot be enlarged.
        self.clamp = min(self.space-MSS, n*K if kind == 'W' and not case.warm else 2*MIB)
        self.threshold = self.clamp if case.warm else min(syn, self.clamp)
        self.limit = min(self.threshold, 65535*self.step) if case.warm else syn
        self.sender_edge = self.limit
        self.una = self.sent = self.next = self.read = 0
        self.saved_space = 64*K if case.warm else min(10*MSS, syn)
        self.last_time = self.last_read = self.ooo = 0
        self.latched = False
        self.repair = deque()
        self.pending = {}
        self.last_window = self.limit
        self.acked_rx = self.deadline = 0
        self.last_sent = 0
        self.applied = False
        self.crossings = [0]
        self.first_effect = self.first_advance = self.resume = None

    def send(self, t):
        if self.repair:
            self.cnt['repairs'] += 1
            return self.repair.popleft()
        if self.sent == self.size:
            return
        n = min(MSS, self.size - self.sent)
        if self.sent+n > self.sender_edge:
            self.cnt['credit_blocked_slots'] += 1
            return
        if self.sent+n > self.una+self.cwnd:
            self.cnt['cwnd_blocked_slots'] += 1
            return
        self.sent += n
        self.last_sent = t
        return self.sent-n, n

    def receive(self, start, n):
        self.pending[start] = n
        self.ooo += n
        while self.next in self.pending:
            width = self.pending.pop(self.next)
            self.ooo -= width
            self.next += width
        if self.case.rewrite and self.cnt['packets'] == 0 and not self.case.warm:
            self.clamp = self.space
        self.cnt['packets'] += 1
        self.threshold = min(self.clamp, self.threshold+2*n)
        self.cnt['peak_queue_bytes'] = max(self.cnt['peak_queue_bytes'], self.queued())

    def queued(self):
        return self.next-self.read+self.ooo

    def requested(self, t):
        if self.action[0] == 'request':
            return self.case.target and t < 5*MS
        return (self.case.target and self.action[0] in ('C1','C2')
                and T0 <= t < (T0+5*MS if self.case.stale else T1))

    def set_clamp(self):
        # Shrink via TCP_WINDOW_CLAMP once on a connected, warm socket.
        self.applied = True
        self.clamp = self.action[1]*K
        self.threshold = min(self.clamp, self.threshold)

    def consume(self, t, n):
        check(0 < n <= self.next-self.read, 'consumption')
        self.read += n
        self.cnt['adjust'] += 1
        while self.read >= len(self.crossings)*WRITE:
            self.crossings.append(t)
        # Equivalent RTT gate with a fixed estimate. Suppress before first RTT.
        if t-self.last_time >= 2000*self.case.delay_us + PERIOD*FRAME:
            self.cnt['eligible'] += 1
            copied = self.read-self.last_read-(self.next-self.read)
            self.last_time, self.last_read = t, self.read
            self.latched = self.requested(t)
            if self.latched and self.action[0] == 'C1' and self.first_advance is None:
                self.first_advance = t-T0
            if copied > self.saved_space:
                self.cnt['growth_branch'] += 1
                base = 2*copied+16*MSS
                extra = 2*(base*(copied-self.saved_space)//self.saved_space)
                if self.action[0] != 'R' and self.space < min(2*MIB,base+extra):
                    self.space = self.clamp = min(2*MIB,base+extra)
                    self.cnt['growth'] += 1
                self.saved_space = copied
        # A dedicated window update only if native cleanup threshold allows it.
        if self.deadline and self.next-self.acked_rx > MSS:
            return True
        cur = self.limit-self.next
        if 2*cur <= self.clamp:
            w, _ = self.select(t)
            if w and w >= 2*cur:
                self.cnt['updates'] += 1
                return True
        return False

    def select(self, t):
        self.cnt['selections'] += 1
        free = max(0, self.space-self.queued())
        if free < min(self.space, self.clamp)//2:
            free = free//self.step*self.step
            if free < max(MSS, self.space//16):
                free = 0
        w = min(65535*self.step, align(min(free,self.threshold), self.step))
        kind, n = self.action
        # C1 reads the generation sampled after the RTT gate. Immediate withdrawal.
        active = self.requested(t) and (kind in ('C2','request') or self.latched)
        if kind == 'C2' and active and self.first_advance is None:
            self.first_advance = t-T0
        return (min(w, n*K) if active and self.step > 1 else w), w

    def ack(self, t):
        w, native = self.select(t)
        prev = self.limit
        floor = align(max(0, prev-self.next), self.step)
        window = min(65535*self.step, max(w, floor))
        changed = window < max(native, floor)
        self.limit = self.next+window
        check(self.limit >= prev and self.limit >= self.sent, 'credit retraction')
        self.cnt['acks'] += 1
        self.cnt['changed'] += changed
        self.cnt['zero'] += window == 0 and self.last_window != 0
        self.cnt['reopen'] += window != 0 and self.last_window == 0
        self.last_window = window
        self.acked_rx, self.deadline = self.next, 0
        return self.next, self.limit, changed, t

    def defer(self, t):
        if not self.case.defer_us or self.ooo or self.next < 10*MSS:
            return False
        if self.next-self.acked_rx > MSS and self.select(t)[0] >= self.last_window:
            return False
        if not self.deadline:
            self.deadline = t+self.case.defer_us*1000
            self.cnt['deferred'] += 1
        return True

    def returned(self, t, ack, edge, changed, emitted):
        if ack < self.una or edge < self.sender_edge:
            return
        self.cwnd = min(512*MSS, self.cwnd+ack-self.una)
        self.una, self.sender_edge = ack, edge
        if changed and self.first_effect is None:
            self.first_effect = t-T0
        if self.first_effect is not None and not self.requested(emitted) and self.resume is None:
            self.resume = t

    def result(self):
        check(self.una == self.sent == self.next == self.read == self.size and
              not self.repair and not self.pending and not self.ooo, 'unfinished flow')
        times = self.crossings
        gaps = [b-a for a,b in zip(times,times[1:])]
        return dict(self.cnt, syn_B=opening(self.action,self.case.first_mss)[0],
                    first_flight_B=self.first if not self.case.warm else None,
                    completion_ns=times[-1], first_MiB_ns=times[16] if len(times)>16 else None,
                    max_ns=max(gaps), p99_ns=quant(gaps,99), p95_ns=quant(gaps,95),
                    excess_ns=sum(max(0,g-2*MS) for g in gaps), over2ms=sum(g>2*MS for g in gaps),
                    decision_ns=self.first_advance, effect_ns=self.first_effect,
                    first_native_ack_arrival_ns=self.resume)


def quant(seq, percent):
    return sorted(seq)[ceil(len(seq)*percent/100)-1] if seq else None


def run(case, action, cost, tx=None):
    """Integer ns. One frame slot per step, including tail. One NAS CPU."""
    check((not case.flows and tx is not None) or case.dose % (case.flows*WRITE) == 0, 'reader geometry')
    # Split the measured service envelope into packet and copy parts.
    # This decomposition is a sensitivity assumption, not process attribution.
    nominal = cost['full' if case.full else 'copy']
    price = nominal - cost['network']
    flows = [Flow(case, action, case.dose//case.flows, price) for _ in range(case.flows)]
    q, rings, events = deque(), deque(), {}
    wait = []
    next_query = 2*MS+case.phase_us*1000
    pulse = T0+case.phase_us*1000
    next_poll = None
    work = polls = peak = losses = 0
    finish = 0
    job = None
    sent_idx = read_idx = 0
    link = ceil(case.delay_us*1000/FRAME)
    remaining = last_sent = None

    def add(slot, kind, i, data):
        events.setdefault(slot, []).append((kind,i,data))

    def ack(slot, i):
        t = slot*FRAME
        extra = 0
        if case.ack_hold_us and 0 <= t-T0 < case.ack_hold_us*1000:
            extra = ceil((T0 + case.ack_hold_us*1000-t)/FRAME)
        add(slot+link+extra,'ack',i,flows[i].ack(t))

    # CPU continuations may finish within a slot. Preserve rounding debt
    # only when continuously busy, never turn idle time into credit.
    for slot in range(ceil(10_000*MS/FRAME)):
        t = slot*FRAME
        for kind, i, data in events.pop(slot, ()):
            if kind == 'ack':
                flows[i].returned(t,*data)
            elif kind == 'repair':
                flows[i].repair.append(data)
            elif len(rings) == RING:
                losses += 1
                add(slot+ceil(20*MS/FRAME),'repair',i,data)
            else:
                rings.append((i,data))
                peak = max(peak,len(rings))
                if next_poll is None:
                    next_poll = slot+PERIOD

        if tx is not None:
            tx.advance(t,flows)
        if action[0] == 'S' and t >= T0 and not flows[0].applied:
            for f in flows:
                f.set_clamp()
        if finish <= t:
            if job:
                kind, i, arg = job
                if kind == 'net':
                    for idx in arg:
                        if not flows[idx].defer(t):
                            ack(slot,idx)
                elif kind == 'copy':
                    if flows[i].consume(t,arg):
                        ack(slot,i)
                elif kind == 'tx':
                    tx.submit(t,arg)
                elif kind == 'query':
                    wait.append(t-arg)
                job = None
            if case.defer_us:
                for i, f in enumerate(flows):
                    if f.deadline and f.deadline <= t:
                        ack(slot,i)
            while case.queries and t >= next_query and len(wait)+len(q) < 144:
                q.append(next_query)
                next_query += 400_000
            if case.block_us and t >= pulse and pulse < T1:
                pulse += 8*MS
                job = ('block',0,0)
                duration = case.block_us*1000
            elif rings and next_poll <= slot:
                count = min(QUOTA,len(rings))
                polls += 1
                members = set()
                for _ in range(count):
                    i,pkt = rings.popleft()
                    flows[i].receive(*pkt)
                    members.add(i)
                next_poll = slot if rings else None
                duration = cost['poll_ns']+count*cost['packet_ns']
                job = ('net',0,sorted(members))
            elif q:
                job = ('query',0,q.popleft())
                duration = 25000
            elif tx is not None and tx.ready(t,flows):
                job = ('tx',0,tx.offer)
                duration = tx.cpu_ns
            elif not T0 <= t < T0+case.pause_ms*MS:
                for _ in flows:
                    i = read_idx
                    read_idx = (read_idx+1)%case.flows
                    f = flows[i]
                    n = min(f.next-f.read,16*K)
                    if n:
                        added = case.slow + (case.read_extra if T0 <= t < T1 else 0)
                        duration = n*f.read_cost//MIB + n*added//K
                        job = ('copy',i,n)
                        break
            if job:
                finish = max(finish,t-FRAME+1)+duration
                work += duration
            else:
                finish = t
        for _ in flows:
            i = sent_idx
            sent_idx = (sent_idx+1)%case.flows
            f = flows[i]
            n_repair = len(f.repair)
            pkt = f.send(t)
            if pkt is not None:
                start,n = pkt
                if not n_repair and not i and 1800 <= start//MSS < 1800+case.holes:
                    losses += 1
                    add(slot+ceil(20*MS/FRAME),'repair',i,pkt)
                else:
                    delay = 20 if case.reordered and start == 900*MSS else 0
                    add(slot+link+delay+1,'dma',i,pkt)
                last_sent = t
                break
        if t >= T1 and remaining is None:
            remaining = dict(awaiting_send=sum(f.size-f.sent for f in flows),
                             flight=sum(f.sent-f.next for f in flows),
                             reader=sum(f.next-f.read for f in flows))
        if not job and not rings and not events and (not case.queries or len(wait) == 144):
            if (tx is None or tx.done()) and all(f.una == f.read == f.size for f in flows):
                break
    else:
        raise ValueError(f'drain stalled {case} {action}')

    metrics = [f.result() for f in flows]
    if not flows:
        check(tx is not None and tx.done(), 'unfinished TX')
        return dict(flow=[], cpu_ns=work, horizon_ns=t, drops=0, sensitive_p99_ns=quant(wait,99),
                    sensitive_max_ns=max(wait,default=None))
    done = max(m['completion_ns'] for m in metrics)
    rates = [1/m['completion_ns'] for m in metrics]
    check(losses == sum(f.cnt['repairs'] for f in flows), 'repair count')
    return dict(flow=metrics, cpu_ns=work, done_ns=done, drain_ns=t-last_sent,
                cpu_ns_per_MiB=round(work*MIB/case.dose),
                horizon_ns=t, polls=polls, ring_peak=peak, drops=losses,
                remaining_at_55ms=remaining, throughput_MiB_s=round(case.dose*1e9/done/MIB,4),
                fairness=round(sum(rates)**2/(case.flows*sum(x*x for x in rates)),6),
                reader_p99_ns=max(m['p99_ns'] for m in metrics),
                sensitive_p99_ns=quant(wait,99), sensitive_max_ns=max(wait,default=None))
