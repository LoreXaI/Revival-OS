"""H3/96 TSO. Logical DMA transactions only, no physical DMA."""
import hashlib
import json
from pathlib import Path
import sys

DRIVER = '8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a'
RING = 512


def check(ok, why):
    if not ok:
        raise ValueError(why)


def shape(size=65536, mss=1448, tso=32, offset=0):
    """Contiguous logical payload, page spans fragmented across SKBs."""
    pos = 0
    slots = []
    while pos < size:
        skb = len(slots)
        stop = min(size, pos+mss*tso)
        batch = []
        while pos < stop:
            end = min(stop, pos+mss)
            batch.append(None)  # coherent header
            while pos < end:
                page = (pos+offset)//4096
                n = min(end-pos, 4096-(pos+offset)%4096)
                check(n>8 or (pos+offset)%8==0, 'tiny unaligned copy excluded')
                batch.append(((skb,page),pos,n))
                pos += n
        slots.append(batch)
    return slots


def spans(batch):
    maps = {}
    for entry in batch:
        if entry:
            key,pos,n = entry
            start,size = maps.get(key,(pos,0))
            check(start+size == pos, 'non-contiguous map')
            maps[key] = (start,size+n)
    return maps


def exercise(batch, start, fault=None, cut=None, early=False, stopped=True):
    # One transaction per SKB. No descriptor published before all maps succeed.
    plan = spans(batch)
    owned = {}
    for i,(key,area) in enumerate(plan.items()):
        if i == fault:
            for prev in reversed(list(owned)):
                del owned[prev]
            return (start,0,len(owned),0)
        owned[key] = area
    last = {v[0]:i for i,v in enumerate(batch) if v}
    queue = {(start+i)%RING:v for i,v in enumerate(batch)}
    check(len(queue)==len(batch)<RING,'ring')
    freed = released = 0
    hw_owned = set(queue)
    consumed = set()
    for i in range(len(batch)):
        index = (start+i)%RING
        if cut == i:
            check(stopped, 'force without DMA stop')
            hw_owned.clear()
        if cut is None or i < cut:
            hw_owned.remove(index)
            consumed.add(index)
        check(index not in hw_owned,'device still owns slot')
        desc = queue.pop(index)
        if desc:
            key,pos,n = desc
            check(key in owned,'early unmap')
            base,length = owned[key]
            check(base <= pos < pos+n <= base+length,'slice')
            if last[key] == i or early:
                del owned[key]  # once, at original base and full length
                released += 1
        if i == len(batch)-1:
            check(not queue and not owned,'premature skb release')
            freed += 1
    check(len(consumed) == (len(batch) if cut is None else cut), 'consumed')
    return ((start+len(batch))%RING,released,len(owned),freed)


def failed_h3(batch, start, nth):
    # No hardware publication. Only the successful streaming mappings count.
    live = []
    cursor = start
    for desc in batch:
        cursor = (cursor+1)%RING
        if desc is not None:
            if len(live)==nth:
                return dict(advanced_slots=(cursor-start)%RING,
                            pending_unmaps=len(live), published=0)
            live.append(desc)
    raise ValueError('failure not hit')


def audit(driver):
    data = Path(driver).read_bytes()
    check(hashlib.sha256(data).hexdigest()==DRIVER,'driver pin')
    source = data.decode()
    submit = source.split('static int txq_submit_tso(')[1].split('static void txq_submit_frag_skb')[0]
    check('goto err_release;' in submit and 'TODO: Release' in submit and
          'dma_unmap' not in submit.split('err_release:')[1], 'review failure path')
    check('if (!IS_TSO_HEADER(txq, desc->buf_ptr))' in source and
          'if (cmd_sts & TX_ENABLE_INTERRUPT)' in source,'reclaim')


def main():
    pieces = shape()
    groups = [len(spans(b)) for b in pieces]
    data = [v for b in pieces for v in b if v]
    desc = sum(map(len,pieces))
    check((desc,len(data),groups)==(107,61,[12,5]), 'geometry')
    check(sum(v[2] for v in data)==65536, 'dose')
    start = RING-7
    failures = resets = vetoes = 0
    for b in pieces:
        expected = ((start+len(b))%RING,len(spans(b)),0,1)
        check(exercise(b,start)==expected,'normal')
        for i in range(len(spans(b))):
            check(exercise(b,start,fault=i)==(start,0,0,0),'rollback')
            failures += 1
        for i in range(len(b)):
            check(exercise(b,start,cut=i)==expected,'halt')
            resets += 1
        for kwargs,reason in [({'early':True},'early unmap'),
                              ({'cut':1,'stopped':False},'force without DMA stop')]:
            try:
                exercise(b,start,**kwargs)
            except ValueError as exc:
                check(str(exc)==reason,'unexpected veto')
                vetoes += 1
            else:
                raise ValueError('missing veto')
        start = expected[0]
    failure_example = failed_h3(pieces[0],start,1)
    check(failure_example==dict(advanced_slots=4,pending_unmaps=1,published=0),
          '2nd map failure')
    check(sum(len(spans(b)) for b in shape(tso=1))==len(data),'no TSO')
    print(json.dumps(dict(driver_sha256=DRIVER, payload_B=65536, mss=1448,
                          tso=32, descriptors=desc, data_maps=len(data),
                          h3_failure_example=failure_example, ideal_maps_per_skb=groups, headers=desc-len(data),
                          skb_releases=len(pieces), partial_failures=failures,
                          stopped_resets=resets, negative_controls=vetoes,
                          maps_tso1=len(data)),sort_keys=True,indent=2))


if __name__ == '__main__':
    if len(sys.argv)>1:
        audit(sys.argv[1])
    main()
