"""Finite traces of the H3/96 SW0 queue. No devices, timing or EJP."""
from itertools import product
import json

RING = 512
STOP = RING - 2*100 - 17
LINK = 0x110000


def need(expr):
    if not expr:
        raise ValueError('MAP2 invariant')


def collect(q, cause, extended, active):
    # One TX ring and one RX ring. Mirror masks, including legacy EXT.
    main = cause & (6 | 1 << (19+q))
    ext = extended & (LINK | (4 if q else 255)) if main & 2 else 0
    end = ((main >> 19) & ~active) >> q
    return (end, (ext & 255) >> q, (main >> 2) & 1, bool(ext & LINK))


def masks():
    count = 0
    for end, done, rx, link, active, noise in product(
            range(2), range(2), range(2), (0,65536,1048576,LINK), range(2), range(256)):
        expected = (end and not active, done, rx, bool(link))
        cause = (end << 19) | (rx << 2) | 2
        need(collect(0, cause, link | done, active) == expected)
        stray = noise & ~4
        hw = ((end << 2 | stray) << 19) | (rx << 2) | 2
        need(collect(2, hw, link | done << 2 | stray,
                     active << 2 | stray) == expected)
        need(collect(2, hw & ~2, 255 | LINK, active << 2) ==
             (expected[0], 0, rx, False))
        count += 1
    # REF enables all EXT TX. Stray EXT2 is outside equivalence.
    need(collect(0,2,4,0)[1] == 4 and collect(2,2,1,0)[1] == 0)
    need((4 | 1).bit_length()-1 == 2)  # raw DONE2 would choose ring 2
    need(collect(2,1<<21,0,4)[0] == 0)  # active HW2 must suppress END
    return count


def lifecycle(q, rx, budget, oom_case, fault, active):
    # Six complete SKBs crossing the physical wrap, TSO plus linear and fragments.
    packets = (1, 3, 128, 128, 1, 64)
    ring = []
    cur = used = 501
    for packet, length in enumerate(packets):
        need(len(ring) < STOP)
        for i in range(length):
            kind = ('header' if length > 3 and not i%2 else
                    'page' if length == 3 and i else 'single')
            ring.append((cur, kind, packet if i == length-1 else None))
            cur = (cur+1) % RING
    stopped = len(ring) >= STOP
    need(stopped and cur < used)
    unmapped = dict(header=0, page=0, single=0)
    released = []
    errors = 0
    trace = []
    ready = len(ring) if fault != 'partial' else 17

    def reclaim(limit, force=False):
        nonlocal used, ready, errors
        count = 0
        while ring and (force or ready) and count < limit:
            slot, kind, last = ring.pop(0)
            need(used == slot)
            used = (used+1) % RING
            ready = max(0,ready-1)
            count += 1
            if fault == 'error' and slot == 0:
                errors += 1
            if kind != 'header':
                unmapped[kind] += 1
            if last is not None:
                released.append(last)
        return count

    end, done, rxf, link = collect(q, (1 << (19+q)) | (bool(rx)<<2) | 2,
                                  (1<<q) | (LINK if fault=='link' else 0), active<<q)
    need(end < 2 and done == 1)
    holes = 0
    refill = oom = False
    fail = oom_case
    if fault == 'reset':
        # port_reset / port_start preserve SW indices. Completion once restarted
        # is a hypothesis; timeout without subsequent completion tested separately.
        trace.append(('restart',cur,used,len(ring)))
        stopped = False
    for turn in range(128):
        tx = credit = 64
        work = 0
        if oom:
            trace.append(('netpoll-zero-no-retry',holes))
            oom = False  # next nonzero poll after timer
        def supply():
            nonlocal holes, credit, fail, oom, refill
            limit = min(16,credit)
            oom = fail and holes > 0
            n = 0 if oom else min(limit, holes)
            fail = fail and not oom
            holes -= n
            credit -= n + int(oom)
            refill = n == limit or oom
            trace.append(('refill',n,oom))
        while work < budget:
            if link:
                link = False
                work += 1
                trace.append(('linkdown',reclaim(RING,True)))
                done = 0
            elif end:
                trace.append(('kick',bool(ring)))
                end = 0
            elif tx and done:
                limit = min(tx,16)
                n = reclaim(limit)
                tx -= n
                done = int(n == limit)
                if stopped and len(ring) <= STOP//2:
                    stopped = False
                    trace.append(('wake',len(ring)))
                trace.append(('reclaim',n))
            elif rxf:
                limit = min(16,budget-work)
                n = min(rx,limit)
                rx -= n
                work += n
                holes += n
                refill |= bool(n)
                rxf = n == limit
                trace.append(('rx',n))
            elif credit and refill and not oom:
                supply()
            else:
                break
        while work == budget and credit and refill and not oom:
            supply()
        deferred = (not tx and done) or (not credit and not oom and refill)
        trace.append(('return',budget if deferred else work,tx,credit,oom))
        need(0 <= tx <= 64 and 0 <= credit <= 64 and work <= budget)
        if ring and not ready and not done:
            ready = len(ring)
            done = collect(q,2,1<<q,0)[1]
            trace.append(('next-DONE',done))
        if not (ring or end or done or rxf or refill or link):
            break
    need(not rx and not holes and not ring and cur == used)
    need(not stopped or fault=='link')
    need(released == list(range(len(packets))) and errors == int(fault=='error'))
    need(unmapped == dict(header=0,page=2,single=163))
    return trace


def main():
    states = masks()
    count = 0
    for args in product((0,1,16,64,100), (1,16,64,128), (False,True),
                        ('normal','partial','error','reset','link'), (0,1)):
        need(lifecycle(0,*args) == lifecycle(2,*args))
        count += 1
    print(json.dumps(dict(mask_vectors=states,paired_lifecycles=count,
                          per_side=dict(descriptors=325,skbs=6,tx_stop=STOP,
                                        tx_wake=STOP//2,tx_credit=64,refill_credit=64),
                          dma_failure_rollback='not proven: H3 err_release TODO',
                          reset_without_done='open', silicon=False),sort_keys=True,indent=2))


if __name__ == '__main__':
    main()
