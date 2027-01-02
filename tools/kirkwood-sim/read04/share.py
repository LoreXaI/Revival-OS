# SPDX-License-Identifier: GPL-3.0-or-later
"""READ-04 v2. Two healthy, spinning HDDs. No MD/ATA operations."""
import json
from hashlib import sha256
from .front import service, grants, START, END, M
from .measured import ROOT, load, Clock

STEP, CYCLE = 512, 16


def fixed(n, phase=0):
    """Last n of 16 commands go to the peer. Keep each run contiguous."""
    return lambda pos, *_: int(((pos-START)//STEP + phase) % CYCLE >= CYCLE-n)


class Idle:
    """One bit retained between groups. No device speed or future finish time."""
    def __init__(self, group, guard=False):
        self.group = group
        self.disk = 0
        self.guard = guard

    def __call__(self, pos, marker, now, first, second, other):
        if self.guard and other:  # no new work on rd1 after observing contention
            return 0
        if (pos-START) % self.group == 0 and first != second:
            self.disk = int(first)
        return self.disk


class Feedback:
    """Use time to consume each part of the last fully delivered cycle.
    Equalize durations, one command adjustment at a time. Separate from Idle."""
    def __init__(self):
        self.share = 8
        self.times = []

    def __call__(self, pos, marker, now, first, second, other):
        step = (pos-START)//STEP
        if step % CYCLE == 0:
            self.times.append([pos, self.share, None, None])
        rec = self.times[0]
        if marker >= rec[0] and rec[2] is None:
            rec[2] = now
        if marker >= rec[0]+(CYCLE-rec[1])*STEP and rec[3] is None:
            rec[3] = now
        if marker >= rec[0]+CYCLE*STEP:
            _, _, a, b = self.times.pop(0)
            self.times[0][2] = now
            self.share = max(2, min(14, self.share + (b-a > now-b) - (b-a < now-b)))
        return int(step % CYCLE >= CYCLE-self.times[-1][1])


def trial(pick, **kw):
    r = service('one', pick=pick, **kw)
    # Includes unused transfers. Count actual commands after the rd0 primer.
    r['peer_pct'] = round(100*r['commands'][1]/(sum(r['commands'])-START//128), 2)
    return r


def group(lead, **kw):
    a, b = kw.get('rate', 100), kw.get('peer', 100)
    pickers = dict(one=None, equal=fixed(8), ratio=fixed(round(CYCLE*b/(a+b))),
                   idle=Idle(lead), feedback=Feedback())
    if kw.get('competitor'):
        pickers['guard'] = Idle(lead, True)
    return {k:trial(v, lead=lead, **kw) for k,v in pickers.items()}


def heads(n, lead, stop=END, floor=0):
    # Move only the first n commands of each next region. No future stop signal.
    assert 0 <= floor <= lead <= 4096 and 1 <= n <= 8
    for marker, off, width in grants(floor, 4096, 0, False, stop+lead):
        if off >= START+4096 and (off-START)%4096 < STEP*n:
            marker = off-128-lead
        if marker < stop:
            yield marker, off, width


def head_test(n, lead, floor=0, **kw):
    schedule = sorted(heads(n, lead, kw.get('stop', END), floor))
    return {k:trial(v, lead=lead, schedule=schedule, **kw)
            for k,v in [('reordered_single', None), ('pair', fixed(8))]}


def stops(lead, n):
    # One entire steady-state cycle sampled every 64 KiB.
    end = START+16*M
    calendar = sorted(heads(n, lead, end))
    result = []
    for stop in range(end-8*M, end, 64):
        args = dict(lead=lead, stop=stop)
        plan = sorted(heads(n, lead, stop))
        assert plan == [r for r in calendar if r[0] < stop]
        assert max(p+w-m for m,p,w in plan) <= lead+640
        r = trial(fixed(8), schedule=plan, **args)
        result.append(r['unused_KiB'])
    return result


def two_files(peer, per_reader, lead):
    # Isolated streams, one per independent disk. Both must finish 264 MiB.
    runs = [service('one', rate=d, cap=per_reader, lead=lead) for d in (100,peer)]
    return dict(peak_budget_KiB=sum(r['max_ahead_KiB'] for r in runs),
                unused_KiB=sum(r['unused_KiB'] for r in runs),
                p99_ms=[r['rest_p99_MiB_ms'] for r in runs],
                per_reader_MiB_s=[r['MiB_s'] for r in runs],
                both_MiB_s=round(2*END/M*1000/max(r['total_ms'] for r in runs), 3))


def tx():
    raw = (ROOT.parents[1]/'eth06/turn84-v1/plateau-84a.json').read_bytes()
    pin = sha256(raw).hexdigest()
    assert pin == '8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065'
    data = json.loads(raw)
    rows = data['rows'][:2]
    assert data['md_no_io'] and [r['id'] for r in rows] == ['eth06-84a-tx-dual-'+p for p in ('ge0','ge1')]
    size = sum(r['size_B'] for r in rows)/2**20
    first = min(r['time'][1] for r in rows)
    # Only process CPU is additive. Global tick windows overlap.
    return dict(pin=pin, MiB=size, rates_MiB_s=[
        round(size*1e9/(max(r['time'][i] for r in rows)-first), 3) for i in (2,3)],
        tx_cpu_ms_MiB=round(sum(r['tx']['cpu_ns'] for r in rows)/1e6/size,4),
        nas_ticks_per_window=[r['nas_ticks'] for r in rows])


def suite():
    cases, sweep, caps, partial, stop = {}, {}, {}, {}, {}
    traces = [t for t in load() if t['profile']=='GROW512']
    for l in (2048,4096):
        for b in (100,75,50,40):
            key = f'{l}-{b}'
            for limit in (0,153):
                name = key if not limit else key+'-cap153'
                cases[name] = group(l, peer=b, cap=limit)
                sweep[name] = [[r['MiB_s'], r['rest_p99_MiB_ms']] for r in
                               (trial(fixed(n), lead=l, peer=b, cap=limit) for n in range(17))]
            if b != 100:
                cases[key+'-swap'] = group(l, rate=b)
        for tag, kw in [('jump2',dict(seek=2)), ('jump20',dict(seek=20)),
                        ('busy',dict(competitor=True)), ('busy40',dict(competitor=True,peer=40)),
                        ('pressure',dict(pressure_at=96*M)), ('gap',dict(gap=3072)),
                        ('start',dict(delay1=200)), ('zone',dict(zone=True))]:
            cases[f'{l}-{tag}'] = group(l, **kw)
        for t in traces:
            cases[f"{l}-{t['lot']}"] = group(l, clock=Clock(t), startup=0)
        for cap in (0,90,110,153,220):
            key = f'{l}-{cap}'
            caps[key] = dict(one=service('one',lead=l,cap=cap), rr=service('rr',lead=l,cap=cap),
                             idle=trial(Idle(l),lead=l,cap=cap))
            partial[key] = {n:head_test(n,l,cap=cap) for n in (1,2,3,4)}
            partial[key+'-floor512'] = {n:head_test(n,l,512,cap=cap) for n in (1,2,3,4)}
        for n in (1,2,3,4):
            stop[f'{l}-{n}'] = stops(l,n)
        for label, kwargs in [('busy',dict(competitor=True)), ('slow',dict(peer=40))]:
            partial[f'{l}-{label}'] = {n:head_test(n,l,**kwargs) for n in (1,2,3,4)}
    # Post-hoc check of a favorable 3/16 point. Rotate the assignment, not the clock.
    phases = {f'{c}-{j}':[[r['MiB_s'], r['rest_p99_MiB_ms']] for r in
              (trial(fixed(3,p),lead=4096,peer=40,cap=c,seek=j) for p in range(16))]
              for c in (0,110,153,220) for j in (5,10,15)}
    return dict(cases=cases, sweep=sweep, phases=phases, caps=caps, heads=partial, unused_by_phase_KiB=stop,
                two_files={f'{b}-{p}-{x}':two_files(b,p,x) for b in (100,75,50,40)
                           for p in (0,76.5,110) for x in (0,512,1024)},
                eth06=tx(), reader_cpu_ms_MiB=[r['counters']['read_cpu_ms_MiB'] for r in traces])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('checks required')
    print(json.dumps(suite(), indent=1, sort_keys=True))
