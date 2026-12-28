# SPDX-License-Identifier: GPL-3.0-or-later
"""Timing of actual application boundaries and sensitivity to work placement."""
from hashlib import sha256
from itertools import accumulate, product
import json
from statistics import median

from sim07.model import Case, COST, DISK, Engine, MIB, PROFILE, stages
from sim07.network import ROOT

PIN='4a8f17211c91fdadbf1a0acf01707d7eb59d741ba957cfc2409e44cc50a5f3cb'


def delivery(run):
    rows, sizes=run['rows'],run['submit_lengths_B']
    volume=list(accumulate(sizes))
    sinks=[r[2] for r in rows]
    if (volume[-1]!=49*MIB or len(rows)!=len(sizes) or not run['single_tree']
        or not all(0<=a<=b<=c for a,b,c in rows)
        or any(a>=b for a,b in zip(sinks,sinks[1:])) or sinks[-1]>run['duration_ns']):
        raise ValueError('incomplete guest stream')
    depth=max(sum(a<=now<b for a,b,_ in rows) for now,_,_ in rows)
    # Full elapsed interval from GET start. Requests can overlap in flight.
    gaps=[b-a for a,b in zip([0]+sinks,sinks)]
    biggest=gaps.index(max(gaps))
    # First completed sink reaching each 8 MiB boundary, no interpolation.
    marks=[0]+[next(t for t,total in zip(sinks,volume) if total>=m*MIB) for m in range(8,49,8)]
    bins=[b-a for a,b in zip(marks,marks[1:])]
    # An equal added stall once at any boundary of a serial stream.
    shocks=None
    if depth==1:
        shocks={}
        for ms in (0,100,200):
            mx=[max(max(gaps),g+ms*10**6) for g in gaps]
            shocks[str(ms)]=dict(worst_ms=max(mx)/1e6, placements_ge500=sum(v>=5e8 for v in mx),
                                 rate=49e9/(run['duration_ns']+ms*10**6))
    # Only for a QD1 stream with one READ per full-size response.
    full=[g for g,n in zip(gaps,sizes) if n==run['cap_KiB']*1024]
    return dict(id=run['id'],cap_KiB=run['cap_KiB'],depth=depth,buffer=run['client_buffer_B'],
                requests=len(rows),rate=49e9/run['duration_ns'],mean_gap_ms=sinks[-1]/len(rows)/1e6,
                worst_ms=max(gaps)/1e6, peak_over_mean=max(gaps)*len(rows)/sinks[-1],
                median_full_ms=median(full)/1e6,full_max_ms=max(full)/1e6,
                first_ms=sinks[0]/1e6, worst_index_1based=biggest+1,
                pauses_ge500=sum(g>=5e8 for g in gaps),bins_8mib_ns=bins, qd1_added_once=shocks)


def partition(duration,n,i):
    return duration*(i+1)//n-duration*i//n


def reshape(stages_in,n):
    """Redistribute production in n serial CPU + DMA + engine slices before TX."""
    jobs=list(stages_in)
    pos=next(i for i,(kind,us) in enumerate(jobs) if kind=='cesa')-1
    worker,dma,engine=jobs[pos-1:pos+2]
    if (worker[0],engine[0])!=('task','cesa') or n<1:
        raise ValueError('unexpected production stages')
    yield from jobs[:pos-1]
    for i in range(n):
        for kind,us in (worker,dma,engine):
            yield kind,partition(us,n,i)
    yield from jobs[pos+2:]


def pressure(primary,variant,rival,interleave):
    c=Case(primary,variant=variant)
    e=Engine()
    done=[0]
    rx=[]
    ops=0
    phase=[]
    def task(service):
        nonlocal ops
        main=service==primary
        b=min(PROFILE[service][0],49*MIB-(len(done)-1)*PROFILE[primary][0]) if main else 65536
        if b<=0:
            e.stop()
            return
        net=COST(service,b,'GE0' if main else 'GE1',variant=variant)
        flow=stages(c,net,DISK('ram')['read'],b,0,0)
        if main:
            ops+=net.cesa_ops
            flow=reshape(flow,net.cesa_ops if interleave else 1)
        def marked():
            seen=False
            for kind,us in flow:
                if main and not seen and kind=='GE0tx':
                    phase.append(e.now)
                    seen=True
                yield kind,us
        def finish():
            (done if main else rx).append(e.now)
            task(service)
        e.launch(service,marked(),finish)

    def bg():
        e.launch('system',iter([('task',9000)]),lambda:None)
        e.later(100000,'background',bg)
    bg()
    if rival:
        task('rx')
    task(primary)
    cpu=e.run()
    if len(phase)!=len(done)-1:
        raise ValueError('missing TX')
    return dict(profile=primary,variant=variant,rx=rival,split=interleave,ops=ops,
        production_cpu_us=sum(v for (s,k),v in cpu.items() if s==primary and k=='task'),
        engine_plus_dma_us=sum(e.device[primary,k] for k in ('dma','cesa')),
        until_tx_us=[t-a for t,a in zip(phase,done)],tx_to_sink_us=[b-t for t,b in zip(phase,done[1:])],
        duration_us=e.now,max_gap_ms=max(b-a for a,b in zip(done,done[1:]))/1000,
        smb_rate=49e6/e.now,rx_rate=len(rx)*62500/e.now,
        max_rx_gap_us=max(b-a for a,b in zip([0]+rx,rx+[e.now])) if rival else None)


def report():
    raw=(ROOT/'f6-86-v1/smb.json').read_bytes()
    if sha256(raw).hexdigest()!=PIN:
        raise ValueError('unexpected ARM926 extract')
    guest=[delivery(r) for r in json.loads(raw)['results']]
    rows=[pressure(*a) for a in product(('smb1','smb8'),('low','base','high'),(False,True),(False,True))]
    return dict(schema='sim07b-geometry-v1',guest86=guest,guest86_sha256=PIN,fit=False,
        hypothetical=rows,rate_units='MiB/s',
        split='equal alternating worker and autonomous work per estimated operation before TX')
