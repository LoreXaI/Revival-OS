"""Event-level counterfactuals. One H3 queue, fixed offers, no hardware fit."""
from collections import Counter, deque
from dataclasses import dataclass
from heapq import heappush, heappop
import json
from itertools import product
from math import ceil
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'asym01'))
from txdma.replay import shape

TICK=10_000_000
CLOCK=200_000_000
Q=16
CREDIT=64


def delay(us):
    return min((us*CLOCK+31_999_999)//64_000_000,16383)*320


@dataclass
class Entry:
    tail: bool
    due: int
    charge: int


def run(policy, period=200000, n=100, seg=0, rx=249920,
        phase=0, irq_wait=5000, end_lead=1000, stall=0, tick=TICK):
    """Integer ns. Events are TX offers, DMA release, causes and polls.
    Derive IRQ anew for each variant. Never import an RX poll caused by TX.
    Producer thresholds refer to descriptors and are separate counterfactuals.
    """
    now=0
    events=[]
    order=0
    stats=Counter()
    def schedule(t,kind,detail=0):
        nonlocal order
        order+=1
        heappush(events,(t,order,kind,detail))
    def irq(t,kind):
        if quiet:
            return
        if policy.startswith('coal') and (kind=='T' or policy.endswith('both')):
            # Two bounds: retain the first interrupt, gate subsequent causes,
            # or defer the entire class until a fixed delay after its first event.
            key='shared' if policy.endswith('both') else 'T'
            limit=delay(int(policy.split('-')[1]))
            if policy.startswith('coalfirst'):
                if t>=gate[key]:
                    gate[key]=t+limit
                else:
                    t=gate[key]
            else:
                if t>=gate[key]:
                    gate[key]=t+limit
                t=gate[key]
        schedule(t,'cause',kind)
    def poll(t):
        nonlocal scheduled
        if not scheduled:
            scheduled=True
            schedule(t,'poll')
    def reclaim(budget):
        nonlocal charge
        stats['locks']+=1
        done=0
        while ring and ring[0].due<=now and done<budget:
            d=ring.popleft()
            done+=1
            if d.tail:
                released.append(now-d.due)
                charge-=d.charge
        stats['desc']+=done
        stats['empty_checks']+=not done
        return done
    def arm():
        nonlocal armed
        if not armed and ring:
            armed=True
            stats['arms']+=1
            schedule((now//tick+1)*tick,'timer')
    ring=deque()
    causes=set()
    gate=Counter()
    released=[]
    armed=scheduled=pending=False
    quiet=policy.startswith('quiet')
    use_rx=policy in ('rx','all') or quiet
    joint=policy in ('joint','both','all')
    guard=policy in ('guard','both','all')
    threshold=int(policy.split('-')[1]) if policy.startswith(('prod-','quiet-')) else 0
    nd=len(shape(tso=seg)[0]) if seg else 1
    # TSO load is an explicit assumption, not measured truesize.
    size=seg*1448+512 if seg else 1024
    wire=seg*1538*8 if seg else 84*8
    for i in range(n):
        schedule(i*period,'publish')
    if rx:
        for t in range(phase,n*period,rx):
            schedule(t,'cause','R')
    charge=wire_free=prev=area=0
    while events:
        now,_,kind,arg=heappop(events)
        area+=(now-prev)*len(ring)
        prev=now
        if kind=='publish':
            if threshold and len(ring)>=threshold:
                stats['producer_checks']+=1
                reclaim(Q)
            if len(ring)>=295 or len(ring)+nd>=512:
                stats['blocked_offers']+=1
                continue
            wire_free=max(now,wire_free)+wire
            due=wire_free+2000
            # One conservative ownership writeback per skb. For continuous
            # queues END occurs only when no next offer is known before fetch.
            for j in range(nd):
                ring.append(Entry(j==nd-1,due,size))
            charge+=size
            stats['sent']+=1
            stats['peak_desc']=max(len(ring),stats['peak_desc'])
            stats['peak_charge']=max(charge,stats['peak_charge'])
            if now+period>=wire_free or now==(n-1)*period:
                irq(max(now,due-end_lead),'E')
            irq(due,'T')
            if quiet:
                arm()
        elif kind=='timer':
            armed=False
            stats['callbacks']+=1
            if ring:
                # Deadline is independent of future TX and RX.
                pending=True
                stats['watchdog_checks']+=1
                poll(max(stall,now))
            else:
                stats['timer_idle']+=1
        elif kind=='cause':
            causes.add(arg)
            if not scheduled:
                stats['irq']+=1
                poll(max(stall,now+irq_wait))
        else:
            assert kind=='poll'
            scheduled=False
            stats['polls']+=1
            flags=causes.copy()
            causes.clear()
            if flags:
                stats['cause_'+''.join(sorted(flags))]+=1
            end='E' in flags
            if end or ('R' in flags and not guard):
                stats['command_reads']+=1
            tx=pending or 'T' in flags
            pending=False
            left=CREDIT
            if 'R' in flags and not tx and use_rx and ring:
                stats['extra_checks']+=1
                tx=True
            if end and not joint:
                stats['kick']+=1
            first=True
            while tx and left:
                k=reclaim(Q)
                left-=k
                if joint and first and not ring:
                    end=False
                first=False
                tx=k==Q
            if joint and end:
                stats['kick']+=1
            if not left and tx:
                pending=True
                stats['repoll']+=1
                poll(now+irq_wait)
            if quiet:
                arm()
    if ring or charge or len(released)!=stats['sent'] or stats['desc']!=nd*stats['sent']:
        raise ValueError('incomplete retirement')
    stats['command_reads']+=stats['kick']
    stats['locks']+=stats['kick']
    stats['pointer_reads']=stats['kick']
    stats['max_lag_ns']=max(released)
    stats['p95_lag_ns']=sorted(released)[ceil(.95*len(released))-1]
    stats['avg_desc_milli']=round(1000*area/max(1,now))
    stats['ns']=now
    return dict(stats)


def report():
    cases=dict(ack=dict(n=1,rx=0),splice={},full=dict(period=800000),
               isolated_tso=dict(n=1,seg=32,rx=0),trunc=dict(period=260000),
               copy=dict(period=600000),stream=dict(seg=20,period=247000),
               no_ack=dict(seg=32,period=400000,rx=0),
               mixed=dict(seg=16,period=350000,rx=191971),
               pressure=dict(stall=750000,seg=20,period=247000))
    policies=['ref','guard','joint','both','rx','all']+[
        f'{kind}-{d}-{tail}' for kind,d,tail in product(
            ('coal','coalfirst'),(64,200,256),('T','both'))]+[
        f'{kind}-{d}' for kind,d in product(('prod','quiet'),(16,32,64))]+['quiet']
    out={k:{p:run(p,**args) for p in policies} for k,args in cases.items()}
    # Marginal comparison with the same independent arrival schedule.
    # RX notifications are generated independently of the TX events.
    phase={}
    for p in policies:
        rows=[run(p,phase=a,end_lead=e,irq_wait=w)
              for a,e,w in product((0,64000,128000,191971),(200,1800),(800,5000))]
        phase[p]={key:[min(r.get(key,0) for r in rows),max(r.get(key,0) for r in rows)]
                  for key in ('irq','polls','command_reads','kick','max_lag_ns','locks')}
    silence={}
    for p in ('ref','rx','quiet','quiet-16'):
        for gap in (191971,249920,500000,1000000,0):
            r=run(p,seg=20,period=247000,rx=gap)
            silence[f'{p}@{gap}']={k:r.get(k,0) for k in (
                'sent','repoll','blocked_offers','peak_desc','peak_charge',
                'max_lag_ns','watchdog_checks','extra_checks','desc')}
    return dict(inputs=cases,ns=True,rows=out,phase_ranges=phase,rx_spacing=silence)


if __name__=='__main__':
    print(json.dumps(report(),sort_keys=True,separators=(',',':')))
