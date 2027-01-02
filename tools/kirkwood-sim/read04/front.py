# SPDX-License-Identifier: GPL-3.0-or-later
"""READ-04. Dependency model, 64 KiB accounting units, integral ns. No device I/O."""
import json
from heapq import heappush, heappop
from pathlib import Path
from diagv3.hdd import overlap
from raid1read.mech.model import duration
from .selector import Pair, replay
from .measured import ROOT, Clock, load, budgets

M, Q, START, END, MS = 1024, 64, 16768, 264*1024, 10**6


def grants(lead, region, phase, boundary, stop):
    # Ordered by consumption threshold, then by file offset. No new credit
    # until growth. Boundary mode advances only the head of the next region.
    out = []
    off = 0
    while off < stop+lead+128:  # stop is not known to the reader
        wide = off >= START
        size = 512 if wide else 128
        marker = off if off < 256 else (192 if off == 256 else off-128)
        if wide:
            credit = min(lead, ((off-START)//1024)*512)
            if not boundary or (off+phase)%region < credit:
                marker -= credit
        if marker < stop:
            out.append((marker,off,size))
        off += size
    return sorted(out)


def service(mode='native', *, rate=100, peer=100, seek=10, startup=10,
            lead=0, region=4096, phase=0, unit=512, boundary=False,
            stop=END, cap=0, gap=0, shared=False, competitor=False, clock=None,
            zone=False, delay1=0, pressure_at=None):
    """Cold contiguous baseline. Cost of local service includes a fixed per-command term
    unless replaced by an empirical end-to-end envelope for rd0. No CPU/IRQ prediction."""
    assert mode in ('native','next','rr','perfect_seek','split','one')
    assert not stop%Q and START-128 <= stop <= END and unit in (128,256,512)
    assert 0 <= lead <= region and lead%512 == 0 and not phase%128
    assert not competitor or mode in ('one','rr')
    assert not lead or mode in ('one','rr')
    pair = Pair()
    pair.reset(0)
    # First user in this sensitivity owns rd0 up to growth for split.
    busy, last, sizes, jumps, counts = [0,0], [None,None], [0,0], [0,0], [0,0]
    jobs, pend, useful, move, done, other = [], [], [], [], {}, []
    arrivals = list(range(300*MS,2101*MS,300*MS)) if competitor else []
    t = consumed = wait = peak = issued = hits = 0
    times = [0]

    def advance(limit):
        nonlocal t, consumed, wait
        while consumed < limit:
            ready = done[consumed]
            wait += max(0,ready-t)
            t = max(t,ready) + (duration(Q,cap) if cap else 0)
            consumed += Q
            if not consumed%M:
                times.append(t)

    def serve_other(until):
        while arrivals and arrivals[0] <= until:
            a = arrivals.pop(0)
            busy[1] = max(busy[1], a) + seek*MS + 50000 + duration(128,peer)
            other.append(busy[1]-a)
            last[1] = -1

    schedule = grants(lead,region,phase,boundary,stop)
    if pressure_at is not None:
        # Keep committed bytes. On pressure, stop extra authorisations, not
        # native progress. One-way withdrawal in this sensitivity only.
        assert mode in ('one','rr') and not boundary
        keep = [x for x in schedule if x[0]<pressure_at]
        high = max(o+w for _,o,w in keep)
        schedule = keep + [x for x in grants(0,region,phase,False,stop) if x[1]>=high]
    for marker, off, width in schedule:
        advance(marker)
        serve_other(t)
        while jobs and jobs[0][0] <= t:
            _, d, end = heappop(jobs)
            pair.done(d,end)
        # Shared hot grant already resident, ignore missing marker as an
        # optimistic upper bound on the continuation of growth.
        if mode == "next" and off == START:
            pair.threshold = region*2
        if shared and off >= START and (off-START)%4096 == 0:
            hits += width
            peak = max(peak, issued + hits - consumed)
            for p in range(off,off+width,Q):
                done[p] = 0
            continue
        chunk = min(width,256 if mode=='split' else unit)
        pieces = []
        for pos in range(off,off+width,chunk):
            lba = 1024*M + pos + phase + ((pos-START)//(8*M)*gap if pos>=START else 0)
            if mode in ('next','native'):
                d = pair.issue(lba*2,chunk*2,0)
            elif mode=='one':
                d = 0
            elif mode=='split':
                d = int(pos!=off)
            else:
                d = (lba//region)%2 if off >= START and (pressure_at is None or marker<pressure_at) else 0
            jump = last[d] is not None and last[d]!=lba
            travel = (startup+d*delay1 if last[d] is None else seek*jump)*MS
            earliest = max(t,busy[d])
            # Oracle, no command overhead for placement, no head drift.
            begin = max(busy[d],t-travel,0) if mode=='perfect_seek' else earliest
            if travel:
                move.append((d,begin,begin+travel))
            a = begin + travel
            if clock and d==0:
                # The last measured MiB includes the wait for the full final
                # parent. Charge its remainder once, not an extra 384 KiB.
                end = min(pos+chunk,END) if pos < END else pos+chunk
                dt = clock.at(end)-clock.at(pos)
            else:
                a += 50000
                speed = peer if d else rate
                dt = duration(chunk,speed*4//5 if zone and pos>=128*M else speed)
            b = a + dt
            if pos < stop:
                useful.append((d,a,a+dt*min(chunk,stop-pos)//chunk))
            pend.append((d,t,b))
            jumps[d] += int(jump)
            busy[d], last[d] = b, lba+chunk
            sizes[d] += chunk
            counts[d] += 1
            if mode in ('native','next'):
                heappush(jobs,(b,d,(lba+chunk)*2))
            pieces.append((pos,b))
        # GEOM-like inner split: same parent completion. Independent upper
        # BIOs of 'unit' KiB, on the other hand, release their own pages.
        for pos, ready in pieces:
            for p in range(pos,pos+chunk,Q):
                assert p not in done
                done[p] = max(x[1] for x in pieces) if mode=='split' else ready
        issued += width
        peak = max(peak, issued + hits - consumed)
    advance(stop)
    drain = max(0,max(b for _,_,b in pend)-t)
    serve_other(10**14)
    both = overlap(useful,t)['both_ns']
    hidden = sum(overlap([x for x in move if x[0]==d]+[x for x in useful if x[0]!=d],t)['both_ns']
                 for d in (0,1))
    gaps = sorted(y-x for x,y in zip(times[1:],times[2:]))
    ms = lambda ns: round(ns/MS,4)
    waste = sum(Q for p in done if p>=stop and done[p]>0)
    assert issued == sum(sizes) == stop+waste-sum(Q for p in done if p<stop and not done[p])
    assert both <= overlap(pend,t)['both_ns']
    return dict(total_ms=ms(t), MiB_s=round(stop*10**9/(M*t),3), first_ms=ms(times[1]),
                rest_MiB_s=round((stop-M)*10**9/(M*(t-times[1])),3),
                rest_p99_MiB_ms=ms(gaps[(99*len(gaps)-1)//100]), rest_max_MiB_ms=ms(gaps[-1]),
                pending_both_ms=ms(overlap(pend,t)['both_ns']), data_both_ms=ms(both),
                positioning_hidden_ms=ms(hidden), prefix_wait_ms=ms(wait), drain_ms=ms(drain),
                sectors=[v*2 for v in sizes], commands=counts, jumps=jumps,
                max_ahead_KiB=peak, unused_KiB=waste, resident_hit_KiB=hits,
                other_max_ms=ms(max(other)) if other else None)


def suite(root=ROOT):
    traces = load(root)
    cases = {}
    def add(name, modes=('one','rr'), **cfg):
        assert name not in cases
        cases[name] = dict(parameters={k:v for k,v in cfg.items() if k!='clock'},
                           results={mode:service(mode,**cfg) for mode in modes})
    standard = ('native','next','rr','perfect_seek')
    for unit in (512,256,128):
        add(f'parent{unit}',standard,unit=unit)
        add(f'parent{unit}-aligned',standard,unit=unit,phase=128)
    for lag in (0,2,5,10,20):
        add(f'lag{lag}',standard+('split',),seek=lag)
    add('fragmented',standard,gap=3072)
    for x in (0,512,1024,2048,4096):
        add(f'slide{x}',lead=x)
        if x:
            add(f'edge{x}',lead=x,boundary=True)
        for when in (START-64,START-128,19*M,20*M+64,32*M+64):
            add(f'stop{when}-{x}',lead=x,stop=when)
    for x in (0,2048,4096):
        for label, config in (
            ('asymmetric',dict(peer=40)),('slow',dict(peer=80)),('zone',dict(zone=True)),
            ('busy',dict(competitor=True)),('occupied',dict(peer=40,competitor=True)),
            ('pressure',dict(pressure_at=96*M)),('shared',dict(shared=True)),('fragment',dict(gap=3072)),
            ('N256_cap',dict(cap=90)),('one_link_cap',dict(cap=110)),('two_link_cap',dict(cap=220)),
            ('consumer',dict(cap=70)),('stagger',dict(delay1=200)),
            ('shortSeek',dict(seek=2)),('longSeek',dict(seek=20)),
            ('phase128',dict(phase=128)),('phase2048',dict(phase=2048)),
            ('region8',dict(region=8192)),('region16',dict(region=16384))):
            add(f'{label}-{x}',lead=x,**config)
    for trace in traces:
        if trace['profile']=='GROW512':
            for x in (0,1024,2048,4096):
                add(f"{trace['lot']}-{x}",lead=x,clock=Clock(trace),startup=0)
    return dict(model='READ-04 v1. Sensitivity, not measured disk timings',
                physical_reader_windows=budgets(traces), historical=replay(), cases=cases)


if __name__ == '__main__':
    import sys
    if not __debug__:
        raise SystemExit('checks required')
    print(json.dumps(suite(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT),
                     indent=1,sort_keys=True))
