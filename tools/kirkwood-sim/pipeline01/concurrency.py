# SPDX-License-Identifier: GPL-3.0-or-later
"""Two independent opens. Event simulation in KiB/ns with READ-04 inputs."""
from hashlib import sha256
from heapq import heappop, heappush
import json

from read04.front import grants, duration, M, MS, END, Q
from read04.measured import ROOT
from read04.selector import Pair
from read04.share import tx

PERIOD = 10*MS


def occupy(now, work, interrupt):
    """External IRQ/other work occupies the beginning of each period."""
    while work:
        phase = now % PERIOD
        if phase < interrupt:
            now += interrupt-phase
        span = min(work, PERIOD-now%PERIOD)
        now += span
        work -= span
    return now


def run(*, extra=0, queue=0, step=Q, ports=2, rate=76.5, seek=10, first=10,
        delay_us=0, sizes=(264,264), pressure=None, peer=100, same=False, retire_queue=False,
        cpu=(0,0), interrupt_us=0, bus=0, passes=(2,2), pace=(0,0), wait_cpu=False,
        schedule=grants, speed=100):
    """Two independent file states, optionally same physical data from offset zero.
    queue is the transport backlog allowing more consumption, before a new quantum.
    cpu costs per useful MiB, bus in MiB/s, pressure removes extra after N MiB.
    schedule and speed optionally inject a different trigger plan and first drive rate.
    """
    assert speed>0 and peer>0
    assert step>0 and Q%step==0 and queue>=0 and queue%step==0
    assert ports in (1,2) and 0<=interrupt_us<10000 and min(sizes)>0
    assert delay_us>=0 and first>=0 and seek>=0 and min(cpu)>=0 and min(pace)>=0
    begin = [0,round(delay_us*1000)]
    cut = pressure*M if pressure is not None else None
    size = [x*M for x in sizes]
    plans = [iter(schedule(extra,4096,0,False,x,cut)) for x in size]
    grant = [next(x) for x in plans]
    md = Pair()
    md.reset(0)
    head, busy, jumps, volume = [None,None],[0,0],[0,0],[0,0]
    disk_jobs, pages, issue = [],{},[[],[]]
    cpu_busy = bus_busy = cpu_total = bus_total = steals = 0
    wait, gate = [0,0], [0,0]
    wire, backlog, high = [0,0],[0,0],[0,0]
    clock = [[],[]]
    waiting = [None,None]
    common_bytes = [0,0]
    common_end = None
    # At equal instants keep READ-04 order. Disk completions precede all issues.
    EXIT, READ, READY, BUS = range(4)
    events = [(t,READ,i,0) for i,t in enumerate(begin)]
    while events:
        t,stage,i,x = heappop(events)
        if stage == READ:
            while disk_jobs and disk_jobs[0][0]<=t:
                _,d,end = heappop(disk_jobs)
                md.done(d,end)
            start = 1024*M*(1+(0 if same else i))
            while grant[i] and grant[i][0]==x:
                _,off,width = grant[i]
                grant[i] = next(plans[i],None)
                key = start+off
                if key in pages:
                    continue
                d = md.issue(2*key,2*width,0)
                jump = head[d] is not None and head[d]!=key
                cost = first if head[d] is None else seek*jump
                end = max(t,busy[d])+round(cost*MS)+50000+duration(width,(speed,peer)[d])
                if len(issue[i])<2:
                    issue[i].append([round(t/1000,3),d])
                heappush(disk_jobs,(end,d,2*(key+width)))
                head[d],busy[d] = key+width,end
                jumps[d] += jump
                volume[d] += width
                for a in range(key,key+width,Q):
                    pages[a] = end
            heappush(events,(max(t,pages[start+x-x%Q]),READY,i,x))
        elif stage == READY:
            # One quantum in hand plus up to queue bytes already accepted.
            x += step
            backlog[i] += step
            high[i] = max(backlog[i],high[i])
            start = max(t,cpu_busy)
            work = round(cpu[i]*MS*step/M)
            cpu_busy = occupy(start,work,interrupt_us*1000)
            wait[i] += start-t
            cpu_total += work
            steals += cpu_busy-start-work
            gate[i] = cpu_busy if wait_cpu else t
            limit = 0 if retire_queue and cut is not None and x>=cut else queue
            if x<size[i]:
                if backlog[i]<=limit:
                    heappush(events,(gate[i],READ,i,x))
                else:
                    waiting[i] = (x,limit)
            heappush(events,(cpu_busy,BUS,i,x))
        elif stage == BUS:
            cost = duration(step*passes[i],bus) if bus else 0
            bus_busy = max(t,bus_busy)+cost
            bus_total += cost
            lane = i%ports
            # The receiver ceiling delays next release, never reserves the link early.
            wire[lane] = max(wire[lane],bus_busy)+duration(step,rate)
            done = wire[lane]
            if pace[i]:
                done = max(done,begin[i]+duration(x,pace[i]))
            heappush(events,(done,EXIT,i,x))
        else:
            assert backlog[i]>=step
            backlog[i] -= step
            if waiting[i] and backlog[i]<=waiting[i][1]:
                heappush(events,(max(t,gate[i]),READ,i,waiting[i][0]))
                waiting[i] = None
            if common_end is None and x==size[i]:
                common_end = t
            if t>max(begin) and (common_end is None or t<=common_end):
                common_bytes[i] += step*1024
            if not x%M:
                clock[i].append(t-begin[i])
    assert not any(backlog) and [len(c) for c in clock]==list(sizes)
    assert max(high)<=queue+step
    elapsed = max(begin[i]+c[-1] for i,c in enumerate(clock))
    assert cpu_total+steals<=elapsed and bus_total<=elapsed
    assert sum(volume)>=(max(size) if same else sum(size))
    common = common_end-max(begin)
    shared = [round(b*1e9/2**20/common,3) if common>0 else None for b in common_bytes]
    gaps = [sorted(y-x for x,y in zip(c,c[1:])) for c in clock]
    return dict(common_MiB_s=shared, both=round(sum(sizes)*1e9/elapsed,3),
                rates=[round(m*1e9/c[-1],3) for m,c in zip(sizes,clock)],
                first_ms=[round(c[0]/MS,4) for c in clock],
                p99_ms=[round(g[(99*len(g)-1)//100]/MS,4) if g else None for g in gaps],
                max_ms=[round(g[-1]/MS,4) if g else None for g in gaps],
                issue_us_member=issue,jumps=jumps,disk_KiB=volume,peak_pending_KiB=high,
                cpu_pct=round(100*cpu_total/elapsed,3), bus_pct=round(100*bus_total/elapsed,3),
                cpu_wait_ms=[round(w/MS,3) for w in wait], interrupt_delay_ms=round(steals/MS,3))


def phase(**kw):
    """Collapse consecutive 25 us samples having identical seek count and mapping."""
    spans = []
    for us in range(11000,13001,25):
        row = run(extra=512,delay_us=us,**kw)
        key = [row['issue_us_member'][1][0][1],sum(row['jumps'])]
        if not spans or spans[-1]['member_jumps']!=key:
            spans.append(dict(lo_us=us,hi_us=us,member_jumps=key,low=row['both'],high=row['both']))
        r = spans[-1]
        r.update(hi_us=us,low=min(r['low'],row['both']),high=max(r['high'],row['both']))
    return spans


def evidence():
    blob = (ROOT.parent/'nfs-v1/physical.json').read_bytes()
    pin = sha256(blob).hexdigest()
    assert pin=='4c8950f7c8ea699801593c7c532b553f3e53d517ac7192d31c7c12c1a67c9332'
    nfs = {}
    observed = json.loads(blob)
    for k in ('nfs-1','nfs-4'):
        row = observed[k]
        ticks = row['server']['cpu'][:8]
        assert row['client']['server_B']==264*2**20
        nfs[k] = dict(ticks=sum(ticks),span_ms=row['span_ns']/MS,
                      global_wide_ms_MiB=round((sum(ticks)-sum(ticks[3:5]))*10/264,4),
                      softirq_wide_ms_MiB=round(ticks[6]*10/264,4))
    return dict(tx=tx(), nfs=nfs, nfs_digest=pin,
                smb_worker_ms_MiB=[round(t*10/49,4) for t in (166,164)],
                smb_digest='00d6f2395e8416f03aff78a3b13a4a77f684efd6ef4254e7ba2b25cb8fce568f')


def need(rate, disk=100, overhead_us=50):
    """Additional KiB to cover one 512 KiB transfer after trigger -128."""
    service = 0.5/disk+overhead_us/1e6
    return round(max(0,min(512,M*rate*service)-128),4)


def suite():
    data = evidence()
    low = data['smb_worker_ms_MiB'][1]
    shapes = dict(ideal={}, queued=dict(queue=128), prepared=dict(queue=128,cpu=(6,6),wait_cpu=True))
    phase_grid = {k:phase(**params) for k,params in shapes.items()}
    edge = {str(us): run(delay_us=us,extra=512) for us in
            (11000,11299.999,11300,12000,12933.987,12933.988,13000)}
    fine = {str(us):run(delay_us=us,extra=512,step=4) for us in (11000,12000,13000)}
    startup = {str(ms):run(delay_us=12000,extra=512,first=ms) for ms in (0,10,410)}
    seek = {str(ms):run(delay_us=12000,extra=512,seek=ms) for ms in (0,2,5,10,20)}
    grain = {f'{rate}-{step}-{q}':run(step=step,queue=q,rate=rate)
             for rate in (76.5,110) for step,values in
             ((64,(0,256,320,384)),(4,(0,264,268,380,384))) for q in values}
    # These are scenario costs, not fitted service coefficients.
    flows = dict(two={}, retire=dict(pressure=96,retire_queue=True), same=dict(same=True), stream=dict(sizes=(264,32),pace=(0,8)),
                 short=dict(sizes=(264,1),delay_us=500000),
                 slow=dict(peer=40), pressure=dict(pressure=96),
                 cpu=dict(cpu=(6,6)), bus=dict(bus=256),
                 pressure_cpu=dict(pressure=96,cpu=(6,6),bus=512,interrupt_us=1000),
                 core_irq=dict(cpu=(6,6),bus=512,interrupt_us=1000),
                 nfs_smb=dict(sizes=(264,49),cpu=(6,low),bus=512,passes=(2,4),pace=(0,13.27)),
                 nfs_smb_costly=dict(sizes=(264,49),cpu=(12,60),bus=256,passes=(2,4),
                                     interrupt_us=1000,pace=(0,13.27)))
    # Bound one and two GE with the READ-04 capacities. Compare same queue and extra.
    grid = {f'{name}-{ports}-{q}-{extra}':run(ports=ports,rate=(110 if ports==1 else 76.5),
                                                queue=q,extra=extra,**params)
            for name,params in flows.items() for ports in (1,2) for q in (0,320)
            for extra in (0,512)}
    return dict(evidence=data,analytical_KiB={str(r):need(r) for r in (8,76.5,110)},
                step64_phase25us=phase_grid,edge=edge,step4=fine,startup=startup,seek=seek,grain=grain,
                flows=flows,grid=grid)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('enable assertions')
    print(json.dumps(suite(),sort_keys=True,indent=1))
