# SPDX-License-Identifier: GPL-3.0-or-later
"""02B slot loop (bfe455c3) with explicit releases, variable RX service and per-event accounting."""
from collections import Counter, deque
from math import ceil
from ..model.loop import FRAME, MIB, MS, WRITE, T0, T1, K, PERIOD, QUOTA, RING, check, quant
from ..overload.recovery import Gate
from .lab import Socket, Work


def run(case, policy, cost, recovery, wire):
    check(policy in ('ref','ideal','gate','timed'), 'policy')
    check(recovery in ('rack','uncut') or isinstance(recovery,int) and recovery>0,'repair')
    check(case.flows>0 and case.dose%(case.flows*WRITE)==0 and case.warm and case.queries,'geometry')
    gate = Gate()
    price = cost['full' if case.full else 'copy'] - cost['network']
    flows = [Socket(case,policy,gate,price,recovery) for _ in range(case.flows)]
    q, rings, events = deque(), deque(), {}
    wait = []
    query_phase = case.phase_us if case.query_phase_us is None else case.query_phase_us
    next_query = 2*MS+query_phase*1000
    bg = Work(case)
    pulse = T0+case.phase_us*1000
    debt=None
    bursts=[]
    first_query=query_end=None
    pause_polls=pause_drained=0
    stall=case.stall_us*1000
    first_copy=[None]*case.flows
    next_poll = None
    work = polls = peak = losses = 0
    finish = 0
    job = None
    sent_idx = read_idx = 0
    link = ceil(case.delay_us*1000/FRAME)
    last_sent = first_drop = None
    seen = Counter()
    before_signal = 0
    snapshot = None

    def add(slot, kind, i, data):
        events.setdefault(slot, []).append((kind,i,data))

    hold_start = T0 + case.ack_offset_us*1000
    last_ack = [-1]*case.flows

    def ack(slot, i):
        t = slot*FRAME
        extra = 0
        if case.ack_hold_us and 0 <= t-hold_start < case.ack_hold_us*1000:
            extra = ceil((hold_start + case.ack_hold_us*1000-t)/FRAME)
        if flows[i].next==flows[i].size:
            extra += ceil(case.tail_ack_us*1000/FRAME)
        release = slot+link+extra
        if case.gap_slots and t>=hold_start:
            release = max(release,last_ack[i]+case.gap_slots)
            last_ack[i] = release
        add(release,'ack',i,flows[i].ack(t))

    def drop(i,pkt,where):
        nonlocal first_drop,before_signal
        if gate.first is None:
            before_signal += 1
        if first_drop is None:
            first_drop = t
        epoch=max(0,(t-pulse)//(case.period_us*1000))
        if not bursts or bursts[-1][0]!=epoch:
            bursts.append([epoch,t,0])
        bursts[-1][2]+=1
        seen[where] += 1
        if isinstance(recovery,int):
            add(slot+ceil(recovery*MS/FRAME),'repair',i,pkt)

    for slot in range(ceil(10_000*MS/FRAME)):
        t = slot*FRAME
        for kind, i, data in events.pop(slot, ()):
            if kind == 'ack':
                flows[i].returned(t,*data)
            elif kind == 'repair':
                flows[i].repair.append(data)
            elif len(rings) == RING:
                losses += 1
                drop(i,data,'overflow')
            else:
                rings.append((i,data))
                peak = max(peak,len(rings))
                if next_poll is None:
                    next_poll = slot+PERIOD

        if snapshot is None and t>=pulse:
            snapshot = [len(rings),peak,polls,len(q),gate.hits]+[f.queued() for f in flows]
        if debt is None and t>=T1:
            arrived=min(144,1+(t-2*MS-query_phase*1000)//400000)
            debt=dict(reader_B=[f.size-f.read for f in flows],queries=arrived-len(wait),
                      future_queries=144-arrived,
                      bg_ns=len(bg.due)*case.block_us*1000-bg.used+
                      (max(0,finish-t) if job and job[0]=='work' else 0))
        if finish <= t:
            if job:
                kind, i, arg = job
                if kind == 'net':
                    gate.update(t,count==QUOTA)
                    for idx in arg:
                        if not flows[idx].defer(t):
                            ack(slot,idx)
                elif kind == 'copy':
                    if first_copy[i] is None:
                        first_copy[i]=t
                    if flows[i].consume(t,arg):
                        ack(slot,i)
                elif kind == 'query':
                    if not wait:
                        first_query=t-arg
                    wait.append(t-arg)
                    query_end=t
                elif kind=='work':
                    bg.complete(t,bg.pending==0)
                job = None
            if case.defer_us:
                for i, f in enumerate(flows):
                    if f.deadline and f.deadline <= t:
                        ack(slot,i)
            while t >= next_query and len(wait)+len(q) < 144:
                q.append(next_query)
                next_query += 400_000
            net=bool(rings and next_poll <= slot)
            available=(next_poll-slot if rings else PERIOD)*FRAME
            blocked=(case.service=='pause' and t>=pulse and t<pulse+case.block_us*1000)
            task=None
            if stall and t>=pulse:
                task=('stall',stall)
                stall=0
            elif case.service!='pause' and case.block_us:
                split=case.action=='split' and bg.turn
                task=bg.job(t,net,bool(q),split and any(f.next>f.read for f in flows),
                            flows,available)
            if task:
                kind,duration=task
                job=(kind,0,None)
            elif net:
                count = min(QUOTA,len(rings))
                polls += 1
                if blocked:
                    pause_polls+=1
                    pause_drained+=count
                members = set()
                for _ in range(count):
                    i,pkt = rings.popleft()
                    flows[i].receive(*pkt)
                    members.add(i)
                next_poll = slot if rings else None
                duration = cost['poll_ns']+count*cost['packet_ns']
                job = ('net',0,sorted(members))
            elif q and not (case.action=='split' and bg.turn==3):
                job = ('query',0,q.popleft())
                duration = 25000
            elif not blocked:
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
            pkt = f.packet(t)
            if pkt is not None:
                start,n,kind = pkt
                wire.append((t,i,start,n,kind))
                add(slot+link+1,'dma',i,(start,n))
                last_sent = t
                break
        if (case.service=="pause" or len(bg.done)==len(bg.due)) and not job and not rings and not events and len(wait)==144 and all(f.drained() for f in flows):
            break
    else:
        raise ValueError(f'drain stalled {case} {policy} {recovery}')

    metrics = [f.result() for f in flows]
    done = max(m['completion_ns'] for m in metrics)
    counts = sum((f.recovery.count for f in flows if f.recovery),Counter())
    counts['fixed'] = sum(f.cnt['repairs'] for f in flows)
    total_lost = sum(seen.values())
    duplicates = sum(f.cnt['duplicates'] for f in flows)
    check(counts['fixed']+counts['retrans']==total_lost+duplicates,'copy accounting')
    check(losses==seen['overflow'] and len(wait)==144,'demand')
    check(sum(n for _,_,n in bursts)==total_lost and len(wait)==144,'event totals')
    return dict(per_reader_ns=[[first_copy[i],flows[i].crossings[1],m['completion_ns'],
                                m['p99_ns'],m['max_ns']] for i,m in enumerate(metrics)],
                query_end_ns=query_end,pause_polls=pause_polls,pause_drained=pause_drained,
                background=bg.metrics() if case.service!='pause' else None,
                debt=debt,bursts=bursts,query_first_ns=first_query,
                rx_first_ns=max(f.crossings[1] for f in flows),
                rx_max_ns=max(m['max_ns'] for m in metrics),cpu_ns=work,horizon_ns=t,rx_ns=done,drain_ns=t-last_sent,
                rx_p99_ns=max(m['p99_ns'] for m in metrics), drops=total_lost,
                sensitive_p99_ns=quant(wait,99),sensitive_max_ns=max(wait),
                ring_peak=peak,pre=snapshot,polls=polls,overflow=losses,
                gate_ns=gate.first, gate_hits=gate.hits, lease_ns=gate.elapsed-max(0,gate.until-t),
                withheld=sum(f.cnt['withheld'] for f in flows),
                drops_before_poll_signal=before_signal,loss_ns=first_drop, wire=counts, duplicates=duplicates,
                ooo=sum(f.cnt['ooo_arrivals'] for f in flows),
                peak_queue=max(f.cnt['peak_queue_bytes'] for f in flows),
                sent=len(wire), times=[f.times for f in flows], completed=[m['completion_ns'] for m in metrics],
                release=[m['first_native_ack_arrival_ns'] for m in metrics])
