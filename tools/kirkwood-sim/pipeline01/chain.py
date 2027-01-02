# SPDX-License-Identifier: GPL-3.0-or-later
"""Ordered sharp bounds, not packet timing. KiB, integer ns, no network."""
from bisect import bisect_right
from collections import defaultdict
from read04.front import START, END, M, MS, duration, grants
from read04.opportunity import rearm

def simulate(rpc=128, depth=2, workers=2, wire=110, disk=100, cell=64, lead=0,
             socket=1024, ack_us=200, client_us=0, stop=END, phase=0,
             fault=None, wait_marker=False, trace=False):
    """Client recycles slots after last byte. Worker releases at enqueue.
    Responses in file order, two workers can touch disjoint parts of a grant.
    No extra thread, BDI, memory grant or credit on the real server.
    """
    assert wire>0 and disk>=0 and client_us>=0 and ack_us>=0
    assert fault in (None,'park','spin','allocstall','lost','tlp','reorder','loss','disconnect','EIO')
    assert rpc>0 and depth>0 and workers>0 and stop%rpc==0 and rpc%cell==0
    assert 0<cell<=64 and 64%cell==0 and socket>=cell and socket%cell==0
    assert phase in range(-128,449,64) and stop>=16*M and lead%64==0
    plan = grants(lead,4096,0,False,stop)
    if fault=='lost':
        assert stop==END
        plan = list(rearm(lead,0))
    if phase:
        # Keep all offsets except the lifetime of the short primer.
        assert not lead and fault!='lost'
        p = START+phase
        # Model only the observed first wide offset. If the seek primer
        # begins on a half step, use one short initial request.
        first=p%128 or 128
        plan=[(0,0,first)]
        plan.extend((max(0,o-128),o,128) for o in range(first,p,128) if o-128<stop)
        plan.extend((o-128,o,512) for o in range(p,stop+128,512) if o-128<stop)
    # Storage completion calendar and a physical page index. A half-open
    # missing tail cannot be sent even when enough credit is available.
    done, inserted = [], []
    pos = tail = issued = reads = data_ns = overlap = 0
    io = []
    host = [0]*workers
    wire_free = enqueue = slot_total = wait = marker_early = markers = 0
    released,acks,times,seen = [],[],[],[]
    queued,wire_ends,arrivals,decisions = [],[],[],[]
    area = defaultdict(int)
    step = duration(cell,wire)
    progress = []  # complete delivered MiB
    for start in range(0,stop,rpc):
        arrive = released[-depth]+client_us*1000 if len(released)>=depth else 0
        arrivals.append(arrive)
        # The request is available at the server. Nothing from this RPC
        # is sent until all requested pages are ready.
        worker = min(range(workers),key=host.__getitem__)
        ready = max(host[worker],arrive)
        limit = start+rpc
        if fault=='EIO' and start<=96*M<limit:
            return dict(client_prefix_KiB=start, requested_failure_KiB=96*M,
                        emitted_KiB=len(acks)*cell, status='failed')
        while pos<len(plan) and plan[pos][0]<limit:
            marker,off,size = plan[pos]
            assert start<=marker and issued==off and marker<=off
            # A marker can be observed before waiting on that same folio.
            # Earlier not-uptodate pages in this RPC must be made ready.
            if marker>start:
                ready=max(ready,done[marker//cell-1])
            if marker<off:
                ready=max(ready,inserted[marker//cell])
            if marker<off and wait_marker:
                ready=max(ready,done[marker//cell])
            if size==512:
                markers+=1
                marker_early+=int(marker<off and ready<done[marker//cell])
            if fault=='allocstall' and off==START+80*M:
                ready+=20*MS
            if disk:
                begin=max(ready,tail)
                cost=10*MS if not off else 0
                if not off and fault in ('park','spin'):
                    cost+=MS*(400 if fault=='park' else 4000)
                data_start=begin+cost+50000
                tail=data_start+duration(size,disk)
                data_ns+=tail-data_start
                io.append((data_start,tail))
                reads+=1
            if trace and size==512 and len(seen)<3:
                seen.append([marker,off,start,ready,tail])
                # Before this grant. The storage and delivery views can
                # reference identical pages, so never sum the two.
                n_ready=bisect_right(done,ready)*cell
                accepted=bisect_right(queued,ready)*cell
                delivered=bisect_right(wire_ends,ready)*cell
                confirmed=bisect_right(acks,ready)*cell
                assert confirmed<=delivered<=accepted<=n_ready<=off
                decisions.append(dict(marker_KiB=marker,cache_filled_KiB=n_ready,
                                      storage_pending_KiB=off-n_ready,accepted_KiB=accepted,
                                      wire_finished_KiB=delivered,acknowledged_KiB=confirmed,
                                      queued_or_sending_KiB=accepted-delivered,
                                      worker_reached_KiB=limit))
            inserted.extend([ready]*(size//cell))
            done.extend([tail]*(size//cell))
            issued+=size
            pos+=1
        assert issued>=limit
        finish=max(ready,done[limit//cell-1])
        wait+=finish-max(host[worker],arrive)
        enqueue=max(enqueue,finish)
        for k in range(start,limit,cell):
            if len(acks)>=socket//cell:
                enqueue=max(enqueue,acks[-(socket//cell)])
            send=max(wire_free,enqueue)
            if k==96*M and fault in ('tlp','reorder','loss'):
                # Sensitivities, not a Linux recovery timer, loss classifier
                # or a claim that DSACK necessarily implies retransmission.
                send+=MS*dict(tlp=20,reorder=2,loss=200)[fault]
            wire_free=send+step
            if trace:
                queued.append(enqueue)
                wire_ends.append(wire_free)
            times.append((send,wire_free))
            ack=wire_free+ack_us*1000
            acks.append(ack)
            # Exclusive byte-time in each stage from server arrival to ACK.
            usable=max(arrive,done[k//cell])
            assert arrive<=usable<=finish<=enqueue<=send<=wire_free<=ack
            area['waiting_page']+=usable-arrive
            area['ready_pre_reply']+=finish-usable
            area['reply_waiting_socket']+=enqueue-finish
            area['socket_unsent']+=send-enqueue
            area['wire']+=step
            area['delivered_pending_ack']+=ack-wire_free
            if not (k+cell)%M:
                progress.append(wire_free)
        released.append(wire_free)
        slot_total+=wire_free-arrive
        host[worker]=enqueue
        if fault=='disconnect' and limit>=96*M:
            break
    # Stage areas stop at ACK of the last cell. Tail of each response is
    # deliberately accounted separately from full-RPC occupancy.
    t=wire_free
    assert len(acks)*cell==limit
    assert sum(area.values())==sum((a-released[i//(rpc//cell)-depth]-client_us*1000
                                   if i//(rpc//cell)>=depth else a) for i,a in enumerate(acks))
    j=0
    for begin,end in io:
        while j<len(times) and times[j][1]<=begin:
            j+=1
        i=j
        while i<len(times) and times[i][0]<end:
            a,b=times[i]
            overlap+=min(b,end)-max(a,begin)
            i+=1
    assert 0<=overlap<=min(data_ns,len(acks)*step)
    gaps=sorted(b-a for a,b in zip(progress,progress[1:]))
    ms=lambda ns:round(ns/MS,4)
    r=dict(MiB_s=round(limit*1e9/(t*M),3),first_ms=ms(progress[0]),
           rest_p99_ms=ms(gaps[(99*len(gaps)-1)//100]),max_ms=ms(gaps[-1]),
           total_ms=ms(t),useful_KiB=limit,grants=reads,
           unused_KiB=issued-limit if disk else 0,overlap_ms=ms(overlap),
           slot_mean=round(slot_total/t,4),whole_RPC_KiB=round(rpc*slot_total/t,3),
           mean_stage_KiB={k:round(v*cell/t,3) for k,v in area.items()},
           markers=markers,early=marker_early,worker_wait_ms=ms(wait),
           wire_ms=ms(len(acks)*step),ack_tail_ms=ms(acks[-1]-t))
    if trace:
        for d,(_,_,_,now,_) in zip(decisions,seen,strict=True):
            d['requested_KiB']=rpc*bisect_right(arrivals,now)
        r['first_markers_KiB_ns']=seen
        r['before_grant']=decisions
    return r
