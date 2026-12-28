# SPDX-License-Identifier: GPL-3.0-or-later
"""One core, closed-loop requests, several independent clocks. Time in us."""
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, asdict
from functools import lru_cache
from math import ceil
from .engine import Engine
from .network import cost, MIB, PROFILE
from .storage import storage_profile, storage_chain

# Coarse, named sensitivity points inspired by P0–P4 idle results. Not load traces.
IDLE = {'off': 0, 'early': 21000, 'p3': 12000, 'p4': 9000}
COST = lru_cache(maxsize=256)(cost)
DISK = lru_cache(maxsize=16)(storage_profile)


@dataclass(frozen=True)
class Case:
    primary: str = 'smb1'
    mib: int = 49
    rival: str = ''
    other_port: str = 'GE1'
    rate: int = 0                  # offered rival MiB/s, 0 means unpaced
    disk: str = 'ram'
    variant: str = 'base'
    idle: str = 'p4'
    dashboard_us: int = 0
    phase_us: int = 0
    ack_every: int | None = None
    quantum_us: int = 2000
    cache_penalty_pct: int = 0
    recovery_us: int = 0           # imposed delay, no inferred packet loss
    wake_us: int = 0
    serial_rx: bool = False        # alternate, strict serialization of entire RX flows

    def validate(self):
        if self.primary not in PROFILE or self.rival and self.rival not in PROFILE:
            raise ValueError('service')
        if self.other_port not in ('GE0', 'GE1') or self.idle not in IDLE:
            raise ValueError('configuration')
        if self.serial_rx and (self.primary, self.rival) != ('rx','rx'):
            raise ValueError('RX pair only')
        if self.rate and not self.rival:
            raise ValueError('missing rival')
        for n in (self.mib, self.phase_us, self.dashboard_us, self.rate, self.cache_penalty_pct,
                  self.recovery_us, self.wake_us):
            if type(n) is not int or n < 0:
                raise ValueError('non-negative integers only')
        if not self.mib or self.mib > 512 or self.rate > 1024:
            raise ValueError('scenario outside model domain')


def stages(c, net, block, size, extra, cold):
    if cold:
        yield 'delay', cold
    if net.direction == 'tx':
        # Read through 1 MiB units so maintenance can interleave at member boundaries.
        for offset in range(0, size, MIB):
            yield from storage_chain(block, min(MIB, size-offset)/MIB)
    yield 'delay', round(net.wait_us)
    if net.direction == 'tx':
        yield 'task', round(net.worker_us * (100+c.cache_penalty_pct)/100)
        if net.cesa_us:
            # DMA is a *part* of the autonomous budget, at most 4 B/B at 500 MiB/s.
            budget = round(net.cesa_us)
            transport = min(budget, round(8000*size/MIB))
            yield 'dma', transport
            yield 'cesa', budget-transport
    reverse = 'rx' if net.direction == 'tx' else 'tx'
    # Aggregate serialization plus ACK return. Split driver work so that
    # a large READ never acts as one interrupt-disabled region.
    n = min(net.irqs, ceil(size/65536))
    for j in range(n):
        for kind, us in ((net.port+net.direction, net.link_us), ('irq',net.irq_us),
                         ('napi',net.napi_us), ('deferred',net.tcp_us),
                         (net.port+reverse,net.ack_link_us)):
            yield kind, round((j+1)*us/n) - round(j*us/n)
    if net.direction == 'rx':
        yield 'task', round(net.worker_us * (100+c.cache_penalty_pct)/100)
    if extra:
        yield 'delay', extra


def simulate(c, detail=False):
    c.validate()
    clock = Engine(c.quantum_us)
    disk = DISK(c.disk)
    data, counters = Counter(), Counter()
    streams = {'primary': (c.primary,'GE0')}
    if c.rival:
        streams['rival'] = (c.rival,c.other_port)
    sinks = {k: [] for k in (*streams, 'md')}
    total = c.mib*MIB
    cold = c.wake_us if disk['controller'] else 0
    marks = []

    def periodic(label, duration, period, start):
        if duration:
            def event():
                clock.launch(label, iter([('task',duration)]), lambda: None)
                clock.later(period, label, event)
            clock.later(start, label, event)

    def transfer(key):
        service, port = streams[key]
        batch = PROFILE[service][0]
        size = min(batch, total-data[key]) if key == 'primary' else batch
        net = COST(service, size, port, variant=c.variant, ack_every=c.ack_every)
        extra = c.recovery_us if key == 'primary' and data[key] < total/2 <= data[key]+size else 0
        block = disk['read'] if service not in ('rx', 'tx') else DISK('ram')['read']
        delay = max(0, cold-clock.now) if block['member_mib'] else 0

        def done():
            data[key] += size
            sinks[key].append(clock.now)
            if data[key]//MIB > (data[key]-size)//MIB:
                marks.append(key)
            for field in ('segments','acks','polls','irqs','cesa_ops'):
                counters[key+'_'+field] += getattr(net,field)
            if key == 'primary' and data[key] == total:
                clock.stop()
                return
            release = round(1e6*data[key]/MIB/c.rate) if key == 'rival' and c.rate else 0
            clock.later(max(0, release-clock.now), key, lambda: transfer(key))

        clock.launch(key, stages(c, net, block, size, extra, delay), done)

    def md():
        def retire():
            sinks['md'].append(clock.now)
            data['md'] += MIB
            md()
        clock.launch('md', storage_chain(disk['background'],1), retire)

    periodic('system', IDLE[c.idle], 100000, c.phase_us%100000)
    periodic('dashboard', c.dashboard_us, 15000000, c.phase_us)
    if disk['background']['member_mib']:
        clock.later(cold, 'md', md)
    transfer('primary')
    if c.rival and not c.serial_rx:
        transfer('rival')
    charged = clock.run()
    t = clock.now
    # Completed deliveries only. CPU intervals include unfinished jobs and preemptions.
    report = dict(duration_us=t, cpu_us=sum(charged.values()), busy_pct=round(100*sum(charged.values())/t,3),
                  actor_us={a:sum(v for (k,_),v in charged.items() if k==a)
                            for a in ('primary','rival','md','system','dashboard')},
                  context_us={k:v//1000 for k,v in sorted(clock.clock.totals.items())},
                  completed=counters, switches=sum(x != y for x,y in zip(marks,marks[1:])))
    for k, times in sinks.items():
        gaps = [b-a for a,b in zip([0]+times,times)]
        unit = MIB if k == 'md' else PROFILE[streams[k][0]][0]
        progress = min(data[k], bisect_right(times, 2000000)*unit) if t >= 2000000 else None
        report[k] = dict(deliveries=len(times), bytes=data[k], bytes_at_2s=progress, MiB_s=round(1e6*data[k]/MIB/t,4),
                         first_us=times[0] if times else None, tail_unfinished_us=t-times[-1] if times else t,
                         max_gap_us=max(gaps,default=None), pauses_ge500ms=sum(v>=500000 for v in gaps))
    if detail:
        report['sinks_us'] = sinks
        # The primary always ends at a clean boundary. A competing operation may still be in flight.
        report['primary_service_us'] = {k:v for (a,k),v in clock.device.items() if a=='primary'}
        report['primary_wait_us'] = {k:v for (a,k),v in clock.wait.items() if a=='primary'}
        if sum(report['primary_service_us'].values())+sum(report['primary_wait_us'].values())+report['actor_us']['primary'] != t:
            raise RuntimeError('primary critical path imbalance')
        report['case'] = asdict(c)
    return report
