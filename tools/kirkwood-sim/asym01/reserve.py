# SPDX-License-Identifier: GPL-3.0-or-later
"""RX slack and residence. No access to hardware."""
from collections import Counter
from itertools import product
import json
import budget

RINGS = (128, 144, 160, 192, 256)
POLICIES = dict(H3={}, E48=dict(early=48), E32=dict(early=32), E16=dict(early=16),
                P104=dict(early=16,pressure=104), P108=dict(early=16,pressure=108),
                P112=dict(early=16,pressure=112))


def need(ok):
    if not ok:
        raise ValueError('RX reserve invariant')


def serialized(events):
    # Timestamps are last-bit times, with the first data frame ending at 0.
    # Preserve FIFO and TX timestamps. Preamble + IFG charged once per frame.
    end = -12304
    out = []
    for t, kind in events:
        if kind != 'tx':
            t = max(t, end+(12304 if kind=='data' else 720))
            end = t
        out.append((t,kind))
    return sorted(out)


def train(gap, phase, every):
    # ACKs generated on a second stream. Delay to the next peer service epoch.
    events = [(t,k) for t,k in budget.trace('pressure') if k != 'ack']
    for i in range(every-1,512,every):
        t = i*12304+12000
        if gap:
            t += (phase-t)%gap
        events.append((t,'ack'))
    return serialized(sorted(events))


def stats(a):
    s = sorted(a)
    return dict(n=len(s), mean=round(sum(s)/len(s),3),
                **{'p'+str(q):s[(q*len(s)-1)//100] for q in (50,95,99,100)})


def run(events, stall, ring, policy, **changes):
    samples = dict(data=[],ack=[])
    r = budget.simulate(events, initial=stall, ring=ring, residence=samples,
                        audit=True, **POLICIES[policy], **changes)
    if 'first_overrun_ns' in r:
        return r
    a = samples['data']+samples['ack']
    need(len(a)==r['calls']['refill'] and len(a)+r['calls']['tx']==len(events))
    return dict(free=ring-r['peak'], rx=stats(a), data=stats(samples['data']),
                ack=stats(samples['ack']), early=r['early_turns'],
                probes=r['calls'].get('probe',0), cpu=r['cpu_model_ns'],
                end=r['end_ns'], first=r['first_rx_return_max_ns'],
                max_refill=r['refill_wait_max_ns'], max_tx=r['tx_wait_max_ns'],
                max_poll=r['poll_max_ns'])


def probe_check():
    # active: curr, ..., fill-1; the rest are holes. Check every possible
    # origin and active size. Examine both sides of each comparator transition.
    checked = 0
    for ring in RINGS:
        for k in (17,21,25):
            for curr in range(ring):
                for posted in range(ring+1):
                    fill = (curr+posted)%ring
                    if posted < k:
                        continue  # less than k even if nothing is complete
                    idx = (fill-k)%ring
                    pos = (idx-curr)%ring
                    need(pos == posted-k and pos < posted)
                    for done in (0,pos,pos+1,posted):
                        need((pos < done) == (posted-done < k))
                        checked += 1
    # With a hole in FIFO visibility, either classification can be wrong.
    # k=2, three posted descriptors. True means DMA-owned.
    for own in ((True,False,True),(False,True,False)):
        need((not own[-2]) != (sum(own)<2))
    return checked


def main():
    raw = budget.trace('pressure')
    refs = {}
    for kind,events in [('mixed',raw),('wire',serialized(raw))]:
        for stall in (750000,850000,900000):
            key = f'{kind}-{stall}'
            refs[key] = {f'{p}-{r}':run(events,stall,r,p)
                         for p,r in product(POLICIES,RINGS) if p[0]!='P' or r==128}
    base = refs['mixed-750000']
    for p,mean,free in (('H3',181245,6),('E32',192508,18),
                        ('E16',204204,25),('P104',183553,18)):
        row = base[p+'-128']
        need(abs(row['rx']['mean']-mean)<1 and row['free']==free)
    need(base['P104-128']['early']==2 and base['E32-128']['early']==11)
    need(base['H3-144']['free']==22)
    for r in RINGS[1:]:
        need(base[f'H3-{r}']['rx']==base['H3-128']['rx'])
    sensitivity = {}
    for every,gap,phase in ((2,0,0),(2,191971,0),(2,191971,96000),
                            (2,320000,0),(16,191971,0),(1,128000,0)):
        ev = train(gap,phase,every)
        for stall in (0,750000,900000,1100000,1400000):
            label = f'{every}-{gap}-{phase}-{stall}'
            variants = {}
            for ring,p in ((128,'H3'),(144,'H3'),(160,'H3'),(192,'H3'),(256,'H3'),
                           (128,'E32'),(128,'P104'),(128,'E16')):
                variants[f'{p}-{ring}'] = run(ev,stall,ring,p)
            # With size-independent service the infinite-ring trajectory
            # determines the first capacity that can complete without loss.
            ceiling = variants['H3-256']
            required = 256-ceiling['free']
            for size in RINGS:
                fixed = variants[f'H3-{size}']
                need(('free' in fixed) == (size >= required))
                if size >= required:
                    need(fixed == {**ceiling, 'free':size-required})
            for penalty in (100,500):
                variants[f'probe-{penalty}'] = run(ev,stall,128,'P104',probe_ns=penalty)
                variants[f'cache-{penalty}'] = run(ev,stall,144,'H3',data_extra=penalty,
                                                    saving=-penalty)
            for ring in RINGS[:3]:
                variants[f'ack-{ring}'] = run(ev,stall,ring,'H3',saving=500)
                variants[f'both-{ring}'] = run(ev,stall,ring,'H3',saving=500,data_extra=-250)
            sensitivity[label] = variants
    admitted = Counter(k for window in sensitivity.values()
                       for k,r in window.items() if 'free' in r)
    return dict(refs=refs, admitted=admitted, sensitivity=sensitivity,
                required={k:256-w['H3-256']['free'] for k,w in sensitivity.items()},
                checked=probe_check(),
                extra_B={ring:(ring-128)*(1824+192+16+4) for ring in RINGS})


if __name__ == '__main__':
    print(json.dumps(main(),indent=2,sort_keys=True,allow_nan=False))
