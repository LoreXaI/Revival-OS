# SPDX-License-Identifier: GPL-3.0-or-later
"""Single queue NAPI sensitivity, fixed arrival replay, no hardware timing claim."""
from collections import Counter, deque
from itertools import product
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/'dma'))
from dma import ranges, need


def trace(mode):
    # Events are work arrivals at the NIC. No backpressure from this host model.
    events = []
    for i in range(512):
        if mode in ("bulk","mixed","pressure"):
            events.append((i*12304, "data"))
        if mode in ("tx","mixed","pressure","paced","port","sparse"):
            t = i*12304
            if mode == "paced":
                t = i*13675
            if mode == "port":
                t += max(0,i-97)*1367
            # 2 descriptors per TX plus one in eight for crossings, batched.
            if i%16 == 15:
                events.extend([(t,"tx")]*34)
            ack = 16 if mode=="sparse" else 2
            if i%ack == ack-1:
                events.append((t+12000,"ack"))
    return sorted(events)


def simulate(events, coal=249920, tx=64, refill=64, quantum=16, early=0,
             saving=0, slow=1, ring=128, initial=0, rx=64, finish=False, audit=False, hysteresis=False,
             residence=None, pressure=0, probe_ns=0, data_extra=0):
    """Integer ns. Recollect events at idle. Stop on first insufficient slot."""
    now = initial
    cursor = used = debt = peak = irq = turns = repolls = 0
    ready = deque()
    completions = deque()
    active = False
    next_edge = 0
    spent, calls = Counter(), Counter()
    polls, waits, tx_waits, held = [], [], [], deque()
    exhausted = Counter()
    first = None
    if finish:
        need(audit and tx == 64 and quantum == 16)
    stats = Counter()
    arrival_wait = []
    transitions = []
    previous_stage = None
    first_delays = []
    wire_delays = []
    def advance(dt):
        nonlocal now, cursor, used, peak, first
        now += dt
        while cursor < len(events) and events[cursor][0] <= now:
            date, kind = events[cursor]
            cursor += 1
            if kind in ("tx", "last"):
                completions.append((date, kind == "last"))
            elif used < ring:
                ready.append((date,kind))
                used += 1
                if audit:
                    transitions.append((date, used))
                peak = max(peak, used)
            elif first is None:
                first = date

    def work(kind, cost):
        nonlocal previous_stage
        if audit and kind != "turn":
            stage = "rx" if kind in ("data","ack") else kind
            if stage != "poll" and previous_stage not in (stage, "poll", None):
                stats["switches"] += 1
            previous_stage = stage
        cost *= slow
        spent[kind] += cost
        calls[kind] += 1
        advance(cost)

    def replace(limit):
        nonlocal debt, used
        count = min(limit, debt)
        work("turn",120)
        for _ in range(count):
            work("refill",2300)
            used -= 1
            if audit:
                transitions.append((now, used))
            debt -= 1
            if audit:
                end, start, date, is_first = held.popleft()
                if is_first:
                    first_delays.append(now-start)
                    wire_delays.append(now-date)
                waits.append(now-end)
            else:
                waits.append(now-held.popleft())
        return count

    while cursor < len(events) or active:
        if not active:
            # Simplifying assumption: next notification observes a common
            # eligibility deadline for RX. A TX completion can bypass it.
            edge = max(next_edge,events[cursor][0])
            for i in range(cursor,len(events)):
                if events[i][0] >= edge:
                    break
                if events[i][1] in ("tx", "last"):
                    edge = events[i][0]
                    break
            advance(max(0,edge-now))
            if ready:
                next_edge = now+coal
            irq += 1
        else:
            repolls += 1
        begin = now
        work("poll",650)
        r,t,f = rx,tx,refill
        freed = extra = 0
        # A TX bit appearing mid-turn is collected when current work empties.
        tx_bit = bool(completions)
        while r:
            if t and tx_bit:
                work("turn",120)
                cap = min(t,quantum)
                for _ in range(cap):
                    if not completions:
                        tx_bit = False
                        break
                    work("tx",650)
                    when, last = completions.popleft()
                    tx_waits.append(now-when)
                    freed += last
                    t -= 1
                    if not t and not freed and audit:
                        stats["no_release"] += 1
                        stats["tail_ready"] += any(item[1] for item in completions)
                    if (not t and not freed and finish and
                            (finish != 'guard' or not (ready or debt))):
                        # One extra lock acquisition. Never peek at a future tail.
                        work("turn",120)
                        stats["extensions"] += 1
                        stats["blocked"] += int(not completions)
                        while extra < 16 and completions and not freed:
                            work("tx",650)
                            when, last = completions.popleft()
                            tx_waits.append(now-when)
                            extra += 1
                            freed += last
                        stats["success"] += freed
                        stats["extra"] += extra
                        if not completions and not freed and extra < 16:
                            tx_bit = False
            elif ready:
                work("turn",120)
                for _ in range(min(r,16)):
                    if not ready:
                        break
                    date, kind = ready.popleft()
                    start = now
                    work(kind, 3600+data_extra if kind == "data" else 2600-saving)
                    if residence is not None:
                        residence[kind].append(now-date)
                    if audit:
                        arrival_wait.append(now-date)
                    r -= 1
                    debt += 1
                    held.append((now,start,date,r==rx-1) if audit else now)
                eligible = early and debt >= early and f and r and ready
                if eligible and pressure and probe_ns:
                    # Charge a hypothetical observation, including its delay.
                    # Occupancy remains an oracle, no packet data is consulted.
                    work("probe", probe_ns)
                if eligible and used >= pressure:
                    while f and debt:
                        f -= replace(min(f,quantum))
                        turns += 1
                        if not hysteresis:
                            break
            elif debt and f:
                f -= replace(min(f,quantum))
            elif t and completions:
                tx_bit = True
            else:
                break
        while not r and f and debt:
            f -= replace(min(f,quantum))
        for kind,n in (("rx",r),("tx",t),("refill",f)):
            exhausted[kind] += int(n==0)
        if audit:
            need(tx-t+extra <= tx+16 and rx-r <= rx and 0 <= f <= refill)
            stats["freed"] += freed
        polls.append(now-begin)
        need(0 <= used == debt+len(ready) <= ring)
        if first is not None:
            return dict(first_overrun_ns=first, peak=peak)
        active = bool(not r or debt or ready or completions or (not t and tx_bit))
    need(used==debt==0 and not held and not completions and not ready)
    need(sum(calls[k] for k in ("data","ack","tx")) == len(events))
    need(calls["refill"] == calls["data"]+calls["ack"])
    detail = {}
    if audit:
        need(stats["freed"] == sum(kind == "last" for _, kind in events))
        detail = dict(audit=dict(stats), first_rx_return_max_ns=max(first_delays,default=0),
                      first_mac_return_max_ns=max(wire_delays,default=0),
                      transitions=calls["turn"], rx_wait_max_ns=max(arrival_wait, default=0),
                      below16_ns=sum(b-a for (a,n),(b,_) in zip(transitions,transitions[1:])
                                     if ring-n < 16))
    return dict(**detail, peak=peak, calls=dict(calls), exhausted=dict(exhausted),
                ns=dict(spent), irq_model=irq, repoll=repolls, early_turns=turns,
                poll_max_ns=max(polls), poll_p95_ns=sorted(polls)[(95*len(polls)-1)//100],
                cpu_model_ns=sum(spent.values()), end_ns=now,
                tx_wait_max_ns=max(tx_waits,default=0), refill_wait_max_ns=max(waits))


def main():
    variants = dict(H3={}, early32=dict(early=32), early16=dict(early=16),
                    TX32=dict(tx=32), TX80=dict(tx=80), RF32=dict(refill=32),
                    Q8=dict(quantum=8), Q32=dict(quantum=32), RX32=dict(rx=32))
    rows = {}
    for mode,c,s in product(("bulk","mixed","pressure","tx","sparse","paced","port"),
                            (128000,249920),(0,500)):
        events = trace(mode)
        params = dict(coal=c,saving=s)
        if mode=="pressure":
            params.update(initial=750000)
        result = {k:simulate(events,**params,**v) for k,v in variants.items()}
        rows[f"{mode}-{c}-{s}"] = result
    need(rows["bulk-249920-0"]==rows["bulk-249920-500"])
    need("first_overrun_ns" in simulate(trace("bulk"),ring=4,initial=200000))
    # Conditional benefit of a shorter return path, at fixed alignment.
    delta = {}
    for length in (96,128,256,512,768,1024):
        delta[length] = dict(Counter(ranges(offset,1536)-ranges(offset,length)
                                     for offset in range(0,4096,32)))
    return dict(variants=variants, rows=rows, saved_pairs_by_offset=delta)


if __name__=="__main__":
    print(json.dumps(main(),indent=2,sort_keys=True))
