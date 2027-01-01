# SPDX-License-Identifier: GPL-3.0-or-later
"""Receiver and sender for the RX-only 02B sensitivity. All times in ns."""
from collections import Counter, deque
from dataclasses import dataclass
from ..model.loop import Case, Flow, K, MSS, MS, FRAME, PERIOD, align, T0


@dataclass(frozen=True)
class Load(Case):
    period_us: int = 8000
    warm_kib: int = 512
    at_pulse: bool = False
    capacity_kib: int = 2048
    query_phase_us: int | None = None
    tick_us: int = 10000
    tail: int = 0             # withhold last N original segments, one flow
    lose_probe: bool = False  # also lose the first tail replica
    ack_offset_us: int = 0
    gap_slots: int = 0
    tail_ack_us: int = 0      # hold final ACKs
    reorder_slots: int = 0


class Gate:
    """One local word updated at poll completion. No knowledge of pulse arrival."""
    def __init__(self):
        self.until = 0
        self.hits = self.elapsed = 0
        self.first = None

    def update(self, now, exhausted):
        if exhausted:
            if self.first is None:
                self.first = now
            self.hits += 1
            end = now + 16*MS
            self.elapsed += end-max(now,self.until)
            self.until = end


class Recovery:
    """Sender-only state. No access to the drop decision or receiver queue."""
    def __init__(self, path_us, tick_us, reduce_cwnd):
        self.tick = tick_us*1000
        self.rtt = 2*path_us*1000 + PERIOD*FRAME
        self.reduce_cwnd = reduce_cwnd
        self.flight = {}   # unacknowledged, unsacked segment -> last transmission
        self.acked = set()
        self.queue = deque()
        self.planned = set()
        self.count = Counter()
        self.una = self.end = self.high = 0
        self.pto = self.rto = None
        self.probe = False
        self.cwnd = 512*MSS
        self.reduced = False
        self.last = 0

    def arm(self,t):
        self.rto = self.pto = None
        if not self.flight:
            return
        self.rto = t + 200*MS + self.rtt
        if self.probe or self.high:
            return
        slack = (200 if self.end-self.una <= MSS else 2)*MS
        self.pto = t + align(2*self.rtt + slack,self.tick)

    def sent(self,t,start,n,kind):
        if kind in ('original','tlp_new'):
            self.end = start+n
            self.last = start
        else:
            self.count['retrans'] += 1
        self.count[kind] += 1
        self.flight[start] = t
        self.arm(t)

    def delivered(self,t,ack,sacks):
        if ack < self.una:
            return
        advance = ack-self.una
        newer = None
        for seq in range(self.una,ack,MSS):
            self.acked.discard(seq)
            if seq in self.flight:
                stamp = self.flight.pop(seq)
                newer = stamp if newer is None else max(stamp,newer)
        self.una = ack
        for seq in sacks:
            if seq >= ack and seq in self.flight:
                stamp = self.flight.pop(seq)
                self.acked.add(seq)
                newer = stamp if newer is None else max(stamp,newer)
        if advance:
            self.probe = False
            if self.high and ack >= self.high:
                self.high = 0
            elif self.reduced and not self.high:
                self.cwnd = min(512*MSS,self.cwnd+max(1,MSS*advance//self.cwnd))
        if newer is not None and self.acked:
            # Simplified RACK at ACK arrivals. t - stamp >= (t - newer) + reo.
            reo = 0 if self.high or len(self.acked)>=3 else self.rtt//4
            for seq,stamp in self.flight.items():
                if stamp < newer and newer-stamp >= reo and seq not in self.planned:
                    if not self.high:
                        self.high = self.end
                        if self.reduce_cwnd:
                            self.cwnd = max(2*MSS,self.cwnd*717//1024)
                            self.reduced = True
                    self.queue.append(seq)
                    self.planned.add(seq)
        if advance or newer is not None:
            self.arm(t)

    def next_packet(self,t,credit,size):
        while self.queue:
            seq = self.queue.popleft()
            self.planned.remove(seq)
            if seq in self.flight:
                return seq,'rack'
        if self.rto is not None and t >= self.rto:
            self.probe = True
            return min(self.flight),'rto'
        if self.pto is not None and t >= self.pto:
            self.probe = True
            self.pto = None
            if self.end<size and min(self.end+MSS,size)<=credit:
                return self.end,'tlp_new'
            if self.last in self.flight:
                return self.last,'tlp_repeat'
        return None


def bounded(field):
    # Flow.consume may test a cleanup ACK immediately after growing both
    # fields. Apply the memory ceiling at assignment, before that test.
    def store(flow,value):
        setattr(flow,field,min(value,flow.case.capacity_kib*K))
    return property(lambda flow:getattr(flow,field),store)


class Receiver(Flow):
    space = bounded('_space')
    clamp = bounded('_clamp')

    def __init__(self,case,policy,gate,read_cost,recovery):
        super().__init__(case,('REF',0) if policy=='ref' else ('C2',128),
                         case.dose//case.flows,read_cost)
        self.policy, self.gate = policy, gate
        self.space = min(case.warm_kib,case.capacity_kib)*K
        self.clamp = self.threshold = self.limit = self.sender_edge = self.space-MSS
        self.times = {}
        self.choice = None
        self.local_edge = self.limit
        self.recovery = Recovery(case.delay_us,case.tick_us,recovery=='rack') if isinstance(recovery,str) else None

    def requested(self,t):
        if self.policy=='gate':
            return t < self.gate.until
        if self.case.at_pulse and t < T0 + self.case.phase_us*1000:
            return False
        return super().requested(t)

    def consume(self,t,n):
        before,changes = self.space,self.cnt['growth']
        self.choice = None
        ack = super().consume(t,n)
        if not ack and self.choice is not None:
            w,native = self.choice
            if native and native >= 2*(self.limit-self.next) and w < native:
                # The cap can prevent a cleanup ACK instead of changing its value.
                self.cnt['withheld'] += 1
                self.times.setdefault('withheld',t)
        if self.space == before and self.cnt['growth'] > changes:
            self.cnt['growth'] -= 1
        return ack

    def receive(self,start,n):
        if start<self.next or start in self.pending:
            self.cnt['duplicates'] += 1
            return
        if start>self.next:
            self.cnt['ooo_arrivals'] += 1
        super().receive(start,n)

    def ack(self,t):
        msg = super().ack(t)
        if msg[2]:
            self.times.setdefault('offer',t)
        # Model a full SACK scoreboard. This idealizes the finite TCP option space.
        return (*msg,tuple(self.pending) if self.recovery else (), self.local_edge)

    def select(self,t):
        w,native = super().select(t)
        if self.requested(t):
            self.times.setdefault('selection',t)
        self.choice = w,native
        self.local_edge = max(self.limit,self.next+native)
        return w,native

    def returned(self,t,ack,edge,changed,emitted,sacks,native_edge):
        if ack < self.una or edge < self.sender_edge:
            return
        super().returned(t,ack,edge,changed,emitted)
        self.native_edge = native_edge
        if changed:
            self.times.setdefault('accepted',t)
        if self.recovery:
            self.recovery.delivered(t,ack,sacks)
            self.cwnd = self.recovery.cwnd

    def packet(self,t):
        r = self.recovery
        special = r.next_packet(t,self.sender_edge,self.size) if r else None
        if special:
            start,kind = special
            n = min(MSS,self.size-start)
            if kind=='tlp_new':
                self.sent += n
        else:
            kind = 'fixed' if self.repair else 'original'
            end = min(self.sent+MSS,self.size)
            if (not self.repair and self.sent<self.size and
                self.sender_edge<end<=min(getattr(self,'native_edge',0),self.una+self.cwnd)):
                self.times.setdefault('blocked',t)
            data = self.send(t)
            if data is None:
                return
            start,n = data
        if r:
            r.sent(t,start,n,kind)
        return start,n,kind

    def drained(self):
        return (self.una==self.read==self.size and
                not (self.recovery and (self.recovery.flight or self.recovery.queue)))
