"""Finite H3 hole/reuse model. DMA ownership transitions, not cycle estimates."""
from pathlib import Path
from itertools import product
import sys
import json

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'dma'))
from dma import ranges, need


def state_space(n):
    # Circular FIFO normalised at the RX consumer. First live slots,
    # then holes in refill order. P = parked, H = unmapped, D = DMA.
    pending = ['D'*n]
    seen = set()
    edges = 0
    while pending:
        state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        live = state.count('D')
        parked = state.count('P')
        need(state.startswith('D'*live))
        # Teardown at this prefix after DMA quiescence.
        need(live + parked == sum(x != 'H' for x in state))
        if live:
            # H includes bad frame, failed small allocation and normal RX.
            pending.extend([state[1:]+x for x in 'HP'])
            edges += 2
        if live < n:
            pending.append('D'*(live+1)+state[live+1:])
            if state[live] == 'H':
                pending.append(state)  # allocation/map failure, retry later
                edges += 1
            edges += 1
    need(len(seen) == 2**(n+1)-1)
    return [len(seen),edges]


def decision(count,first,last,error,small,aligned,reserve,size):
    ok = first and last and not error and 20 <= count <= size
    fast = ok and count <= 128 and small and aligned and not reserve and size == 1536
    if not fast:
        return ("ordinary" if ok else "discard",size)
    sync = (count+31) & ~31
    frame = bytes(i%251 for i in range(count))
    packet = frame[:sync][2:2+count-6]
    need(packet == frame[2:-4] and sync <= size and sync >= count)
    return ("copy",sync)


def report():
    outcomes = dict(copy=0,ordinary=0,discard=0)
    for count,bits,size in product(range(1540),product((0,1), repeat=6),(1536,1504)):
        name,_ = decision(count,*bits,size)
        outcomes[name] += 1
    need(outcomes['copy']==109)
    need(decision(72,1,1,0,1,1,0,1536)==('copy',96))
    stats = {}
    for stride in (1824,1920,2048):
        starts = [(32768-i*stride+32+stride-1824)%4096 for i in range(1,32768//stride+1)]
        stats[str(stride)] = {}
        for count in (66,72,96,128):
            short = (count+31)&~31
            full = sum(ranges(x,1536) for x in starts)
            partial = sum(ranges(x,short) for x in starts)
            stats[str(stride)][str(count)] = dict(slots=len(starts), ref_pairs=2*full,
                cb_pairs=full+partial, copied_B=count-6, cpu_sync_B=short, device_sync_B=1536)
    return dict(decisions=outcomes, rings={str(n):state_space(n) for n in (1,2,4,8,12)},
                per_slab=stats)

print(json.dumps(report(),indent=2,sort_keys=True))
