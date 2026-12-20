# SPDX-License-Identifier: GPL-3.0-or-later
"""Coarse two-service scheduler. No provider identification or physical TCP fit."""
from collections import Counter, deque
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count

from core.lab import PROFILES
from dataset.rules import check
from .ethernet import SEEDS

KIB = 1024
MIB = 1024*KIB
SECOND = 10**9
CREDIT = 64*KIB
GRANT = 512
READS = (8*MIB, 256*KIB)
SOCKET = 256*KIB
QUANTUM = 4_000_000
CHUNK = 96*KIB
CCM_LIMIT = 128*KIB
TICK = 100_000_000
STOCK, GATHER, STREAM = "stock", "gather", "stream96"


def ceil_div(n, d):
    return (n+d-1)//d


def geometry(payload, profile=STOCK, *, measured_message=None):
    """The +80 rule is for one non-compounded, full or residual GET response."""
    check(type(payload) is int and payload>0, "payload")
    check(profile in (STOCK, GATHER, STREAM), "unsupported pipeline")
    size = payload+80 if measured_message is None else measured_message
    check(type(size) is int and size>=payload, "message")
    return dict(payload_bytes=payload, message_bytes=size, profile=profile,
                under_stock_limit=size<=CCM_LIMIT,
                software_batches=ceil_div(size, CHUNK) if profile==STREAM else 1,
                stream_residue_bytes=size%CHUNK if profile==STREAM else None)


@dataclass
class Work:
    flow: str
    task_id: int
    phase: str
    remaining: int
    ready: int
    finish: object


class Application:
    """One CPU, round robin within a class, weighted slots across services."""
    def __init__(self, read, nfs, seed, *, depth=4, profile=STOCK, tick=TICK, horizon=60*SECOND,
                 arbiter=None, trace=False):
        check(read in READS and nfs in ("8","free"), "unsupported comparison")
        check(seed in SEEDS and depth in (1,2,4) and horizon>0 and tick>=0, "settings")
        self.read, self.nfs, self.seed = read, nfs, seed
        self.depth, self.profile = depth, profile
        self.tick, self.horizon = tick, horizon
        self.arbiter, self.trace = arbiter, [] if trace else None
        self.geometry = geometry(read, profile)
        self.credits = ceil_div(read,CREDIT)
        self.charged = 0
        self.budget = GRANT
        self.events = []
        self.serial = count()
        self.now = self.busy_until = self.wire_until = 0
        self.cpu = Counter()
        self.wait = Counter()
        self.stats = Counter()
        self.queues = {"smb":deque(), "nfs":deque()}
        self.slot = 0
        self.ready_to_send = set()
        self.sending = False
        self.next_send = 1
        self.tcp, self.callback, self.local = [], [], []
        self.nfs_live = 0
        # The two observed CPU medians bracket a synthetic midpoint. Each seed
        # selects a scenario, not an independent hardware measurement.
        ts = PROFILES["software"]["cpu_ns_per_8MiB"]
        self.cpu8 = (ts[0], (ts[0]+ts[-1])//2, ts[-1])[SEEDS.index(seed)]

    def at(self, t, fn, *args):
        check(t >= self.now, "non-monotone event")
        heappush(self.events, (t,next(self.serial),fn,args))

    def marker(self, ident, phase, size):
        if self.trace is not None and ident <= self.depth+1:
            self.trace.append(dict(time_ns=self.now,read_id=ident,phase=phase,bytes=size))

    def submit(self, flow, ident, phase, ns, done):
        self.queues[flow].append(Work(flow,ident,phase,ns,self.now,done))

    def dispatch(self):
        for _ in range(3):
            flow = ("smb","nfs","nfs")[self.slot]
            self.slot = (self.slot+1)%3
            if self.queues[flow]:
                job = self.queues[flow].popleft()
                break
        else:
            return
        self.wait[flow] += self.now-job.ready
        spent = min(QUANTUM, job.remaining, self.horizon-self.now)
        check(spent>0, "empty service")
        self.busy_until = self.now+spent
        self.cpu[job.phase] += spent
        job.remaining -= spent
        self.at(self.busy_until,self.release,job)

    def release(self, job):
        if job.remaining:
            job.ready = self.now
            self.queues[job.flow].append(job)
        else:
            if job.flow=="smb":
                self.marker(job.task_id,job.phase,self.read)
            job.finish()

    def dma(self, flow, size, done):
        if self.arbiter is None:
            done()
            return
        r = self.arbiter.reserve(self.now, flow, size)
        for k in ("queue_ns","bus_ns","memory_ns","dma_ns"):
            self.stats["reserved_"+k] += getattr(r,k)
        self.at(r.end_ns,done)

    def post_read(self):
        check(self.charged+self.credits<=self.budget, "SMB credits")
        self.charged += self.credits
        self.stats["issued_reads"] += 1
        i = self.stats["issued_reads"]
        self.marker(i,"issued",self.read)
        def prepare():
            self.submit("smb",i,"prepare",200_000+2*self.read,copy)
        def copy():
            self.submit("smb",i,"copy",self.read*(10 if self.profile==STOCK else 5),ccm)
        def ccm():
            # Partition the stock call. Its observed CPU time already includes
            # copies. Only this residual term is attributed to the CCM stage.
            call = self.cpu8*self.geometry["message_bytes"]//(8*MIB+80)
            extra = (self.geometry["software_batches"]-1)*5000
            self.submit("smb",i,"ccm",call-10*self.read+extra,ready)
        def ready():
            self.ready_to_send.add(i)
            self.send_next()
        self.dma("smb", self.read, prepare)

    def send_next(self):
        if self.sending or self.next_send not in self.ready_to_send:
            return
        self.sending = True
        self.ready_to_send.remove(self.next_send)
        self.send_chunk(self.next_send,self.read)

    def send_chunk(self, i, remaining):
        n = min(SOCKET, remaining)
        def socket():
            self.stats["smb_sent_bytes"] += n
            self.wire(n+80 if remaining==self.read else n, delivered)
        def delivered():
            self.tcp.append(self.now)
            self.marker(i,"tcp",n)
            self.stats["smb_tcp_bytes"] += n
            if remaining>n:
                self.send_chunk(i,remaining-n)
            else:
                self.sending = False
                self.next_send += 1
                self.at(self.now+100_000,self.complete_read,i)
                self.send_next()
        self.submit("smb",i,"socket",4*n+100_000,socket)

    def wire(self, wire_bytes, done):
        # Shared FIFO at a nominal 1 Gbit/s. Packet framing and loss omitted.
        self.wire_until = max(self.now,self.wire_until)+8*wire_bytes
        self.at(self.wire_until,done)

    def complete_read(self, i):
        self.stats["smb_callback_bytes"] += self.read
        self.callback.append(self.now)
        self.marker(i,"read",self.read)
        self.charged -= self.credits
        local = ceil_div(self.now,self.tick)*self.tick if self.tick else self.now
        self.at(local,self.complete_local,i)
        if self.now < self.horizon:
            self.post_read()

    def complete_local(self, i):
        self.local.append(self.now)
        self.stats["smb_local_bytes"] += self.read
        self.marker(i,"local",self.read)

    def post_nfs(self):
        self.nfs_live += 1
        self.stats["nfs_issued_bytes"] += SOCKET
        i = self.stats["nfs_issued_bytes"]//SOCKET
        def ready():
            self.submit("nfs",i,"nfs",30*SOCKET,send)
        def send():
            self.wire(SOCKET,delivered)
        def delivered():
            self.stats["nfs_bytes"] += SOCKET
            self.nfs_live -= 1
            if self.nfs=="free" and self.now<self.horizon:
                self.post_nfs()
        self.dma("nfs", SOCKET, ready)

    def run(self):
        for _ in range(self.depth):
            self.post_read()
        if self.nfs=="free":
            for _ in range(4):
                self.post_nfs()
        else:
            for t in range(0,self.horizon,SECOND//32):
                self.at(t,self.post_nfs)
        while self.now < self.horizon:
            while self.events and self.events[0][0]==self.now:
                _,_,fn,args = heappop(self.events)
                fn(*args)
            if self.now >= self.busy_until:
                self.dispatch()
            end = min(self.events[0][0],self.horizon) if self.events else self.horizon
            if self.busy_until <= self.now:
                self.cpu["idle"] += end-self.now
            self.now = end
        while self.events and self.events[0][0]==self.now:
            _,_,fn,args = heappop(self.events)
            fn(*args)
        return self.report()

    def report(self):
        s = self.stats
        for key in ("smb_local_bytes","smb_callback_bytes","smb_tcp_bytes",
                    "smb_sent_bytes","nfs_bytes"):
            s.setdefault(key,0)
        busy = self.horizon-self.cpu["idle"]
        check(sum(self.cpu.values())==self.horizon, "CPU accounting")
        issued = s["issued_reads"]*self.read
        pending = issued-s["smb_callback_bytes"]
        check(0<=s["smb_local_bytes"]<=s["smb_callback_bytes"]<=s["smb_tcp_bytes"]
              <=s["smb_sent_bytes"]<=issued, "SMB bytes")
        check(s["smb_tcp_bytes"] == len(self.tcp)*SOCKET and
              s["smb_callback_bytes"] == len(self.callback)*self.read and
              s["smb_local_bytes"] == len(self.local)*self.read, "delivery records")
        check(0<=self.charged<=self.budget and
              self.charged*self.read == self.credits*pending, "credits")
        check(0<=pending<=self.depth*self.read and
              s["smb_sent_bytes"]-s["smb_tcp_bytes"] in (0,SOCKET), "outstanding SMB requests")
        check(self.next_send == 1+s["smb_tcp_bytes"]//self.read, "read ordering")
        check(self.nfs_live*SOCKET+s["nfs_bytes"]==s["nfs_issued_bytes"], "NFS bytes")
        unobserved = s["smb_callback_bytes"]-s["smb_local_bytes"]
        nfs_pending = s["nfs_issued_bytes"]-s["nfs_bytes"]
        useful = s["nfs_bytes"]+s["smb_local_bytes"]
        def pause(seq):
            return max(b-a for a,b in zip([0]+seq, seq+[self.horizon]))
        # This is an independent sensitivity assumption for ETH actions per
        # transmitted 16 KiB, not calibration of MAC IRQs from payload sizes.
        irq = ceil_div(s["smb_tcp_bytes"]+s["nfs_bytes"],16*KIB)
        return dict(source_kind="modeled",status="success" if useful and self.local else "no_progress",
                    seed=self.seed,nfs=self.nfs,read_bytes=self.read,depth=self.depth,
                    duration_ns=self.horizon,observer_ns=self.tick,profile=self.profile,
                    provider_hypothesis="software",cpu_per_8MiB_ns=self.cpu8,
                    smb_pending_bytes=pending,smb_unobserved_bytes=unobserved,
                    nfs_pending_bytes=nfs_pending,censored=bool(pending or unobserved or nfs_pending),
                    charged=self.charged,
                    cpu_ns=busy,cpu_by_stage_ns=dict(self.cpu),wait_sums_ns=dict(self.wait),
                    smb_pause_ns=pause(self.local),read_pause_ns=pause(self.callback),
                    tcp_pause_ns=pause(self.tcp),smb_Bps=s["smb_local_bytes"]*SECOND/self.horizon,
                    nfs_Bps=s["nfs_bytes"]*SECOND/self.horizon,throughput_Bps=useful*SECOND/self.horizon,
                    cpu_ms_MiB=busy*MIB/1e6/useful if useful else None,
                    irq_MiB=irq*MIB/useful if useful else None,
                    irq_eth_per_s=irq*SECOND/self.horizon,
                    missing_reason={} if useful else {"irq_MiB":"no delivered bytes",
                                                      "cpu_ms_MiB":"no delivered bytes"},**dict(s))
