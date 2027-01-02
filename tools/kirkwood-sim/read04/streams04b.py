# SPDX-License-Identifier: GPL-3.0-or-later
"""Two readers, one unmodified READ-04 Pair, two spinning HDDs. No device I/O."""
from collections import deque
from heapq import heappop, heappush
from itertools import groupby
import json

from .front import grants, duration, MS, M, END, Q
from .selector import Pair
from .share import two_files


def run(lead=512, rate=(100,100), cap=(76.5,76.5), delay_ms=0,
        separation=1024*M, hold_ms=None, short=False, shared_link=False,
        serial=False, queue_kib=0, first_cost=(10,10), fragment=0):
    """KiB offsets. Two events per quantum, reader requests then transport.
    Separation is in mapped sectors' logical order, before optional extent gaps.
    hold_ms is a sensitivity on the retention of completed grants only.
    """
    assert separation >= 0 and not separation%Q and delay_ms>=0
    assert not shared_link or cap[0]==cap[1]
    assert queue_kib >= 0 and not queue_kib%Q
    pipes = [deque(),deque()]
    wire = [0,0]
    disk = Pair()
    disk.reset(0)
    sizes = [END, M if short else END]
    begin = [0, delay_ms*MS]
    events = [(t,0,i,0) for i,t in enumerate(begin)]
    schedules = [iter(grants(lead,4096,0,False,n)) for n in sizes]
    following = [next(s) for s in schedules]
    clock = [[],[]]
    busy, last, jumps = [0,0], [None,None], [0,0]
    completions, cache = [], {}
    pinned = [{},{}]
    by_member = [[0,0],[0,0]]
    hit = join = peak = commands = 0
    worker = 0
    while events:
        t, deliver, i, offset = heappop(events)
        if deliver:
            # One physical lane serializes both consumers only in shared_link.
            pipe = pipes[i]
            lane = 0 if shared_link else i
            finish = max(t,wire[lane])+duration(Q,cap[i])
            wire[lane] = finish
            pipe.append(finish)
            advance = max(t,pipe.popleft()) if len(pipe)>queue_kib//Q else t
            offset += Q
            if offset%M==0:
                clock[i].append(finish-begin[i])
            if offset < sizes[i]:
                heappush(events,(advance,0,i,offset))
            continue
        if t < worker:
            heappush(events,(worker,0,i,offset))
            continue
        while completions and completions[0][0]<=t:
            _,d,end = heappop(completions)
            disk.done(d,end)
        while following[i] and following[i][0]==offset:
            _,p,n = following[i]
            following[i] = next(schedules[i],None)
            peak = max(peak,p+n-offset)
            # Mapped keys. A pending page is always shared. Contiguous cache
            # misses inside each grant become separate independent BIOs.
            def mapped(x):
                a = x+i*separation
                return 1024*M+a+(a//(8*M))*fragment

            def group(x):
                lba = mapped(x)
                done = cache.get(lba)
                if done is not None and (hold_ms is None or t<=done+hold_ms*MS):
                    return None
                return lba-x

            for gap, seq in groupby(range(p,p+n,Q),group):
                cells = list(seq)
                if gap is None:
                    for x in cells:
                        ready = cache[mapped(x)]
                        hit += Q
                        join += Q*(ready>t)
                        pinned[i][x] = ready
                    continue
                lba, width = cells[0]+gap, len(cells)*Q
                d = disk.issue(lba*2,width*2,0)
                seek = last[d] is not None and last[d]!=lba
                cost = first_cost[d] if last[d] is None else 10*seek
                ready = max(t,busy[d])+cost*MS+50000+duration(width,rate[d])
                busy[d], last[d] = ready,lba+width
                jumps[d] += seek
                by_member[i][d] += width
                commands += 1
                heappush(completions,(ready,d,2*last[d]))
                for x in cells:
                    cache[x+gap] = pinned[i][x] = ready
        available = max(t,pinned[i].pop(offset))
        if serial:
            worker = available  # one worker held only during a blocking miss
        heappush(events,(available,1,i,offset))
    ends = [c[-1] for c in clock]
    total = max(b+e for b,e in zip(begin,ends))
    gaps = [sorted(y-x for x,y in zip(c,c[1:])) for c in clock]
    physical = sum(map(sum,by_member))
    assert physical+hit == sum(sizes)+Q*sum(map(len,pinned))
    return dict(both_MiB_s=round(sum(sizes)*1e9/M/total,3),
                per_reader_MiB_s=[round(n*1e9/M/e,3) for n,e in zip(sizes,ends)],
                first_ms=[round(c[0]/MS,4) for c in clock],
                rest_p99_ms=[round(g[(99*len(g)-1)//100]/MS,4) if g else None for g in gaps],
                rest_max_ms=[round(g[-1]/MS,4) if g else None for g in gaps],
                physical_KiB=physical, by_reader_member_KiB=by_member, commands=commands,
                jumps=jumps, shared_KiB=hit, pending_shared_KiB=join,
                peak_ahead_per_reader_KiB=peak, logical_tail_KiB=Q*sum(map(len,pinned)),
                drain_ms=round(max(0,max(busy)-total)/MS,4))


def suite():
    cases = dict(two_ports={}, one_port=dict(shared_link=True,cap=(110,110)),
                 serial_worker=dict(serial=True), slow_peer=dict(rate=(100,40)),
                 delayed_peer=dict(first_cost=(10,410)), fragments=dict(fragment=3072),
                 same_far=dict(separation=384*M), same_offset=dict(separation=0),
                 lag8=dict(separation=8*M), lag8_short_cache=dict(separation=8*M,hold_ms=10),
                 short=dict(short=True,delay_ms=500), short_late=dict(short=True,delay_ms=501),
                 short_idle_peer=dict(short=True,delay_ms=500,first_cost=(10,410)))
    results = {f'{name}-{lead}':run(lead=lead,**args)
               for name,args in cases.items() for lead in (0,512,1024)}
    for lead in (0,512,1024):
        ref = two_files(100,76.5,lead)
        assert results[f'two_ports-{lead}']['both_MiB_s']==ref['both_MiB_s']
    delivery = {f'{cap}-{q}-{lead}': run(lead=lead,cap=(cap,cap),queue_kib=q)
                for q in range(0,513,Q) for lead in (0,512) for cap in (76.5,110)}
    return dict(cases=cases,results=results,delivery=delivery,
                stagger_buffered={str(t):run(delay_ms=t,queue_kib=128) for t in (11,12,13)},
                stagger={str(t):run(delay_ms=t) for t in (0,11,12,13,16,20,50,100,500,501)})


if __name__ == '__main__':
    print(json.dumps(suite(),sort_keys=True,indent=2))
