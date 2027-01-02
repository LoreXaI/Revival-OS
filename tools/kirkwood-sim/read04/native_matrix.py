# SPDX-License-Identifier: GPL-3.0-or-later
"""READ-04. Compare selectors on the same contiguous READ-04 v2 grant calendar."""
import json
from hashlib import sha256

from .front import service, M, START
from .selector import choose
from .share import Idle, STEP

LEADS = 0, 512, 1024, 2048, 4096
REGION = 4096


class Sequential:
    """Two readable rotational members. No reordering, holes, or partial BIOs.

    Consecutive LBAs imply exactly one sequential member after the initial
    issue. head_position never points beyond next_seq_sect, so cannot change
    the choice. Only zero vs nonzero pending matters on this path. As in v2
    the independent competing requests occupy rd1 externally, not md0.
    """
    def __init__(self, mode, group, primer=False, phase=0):
        self.mode = mode
        self.group = group
        self.base = 1024*M + phase
        self.seq = 0
        self.start = [2*self.base, None]
        self.nxt = [0 if primer else 2*(self.base + START), 0]
        self.ff = self.extra = self.idle_switches = self.changes = 0

    def __call__(self, pos, marker, now, first, second, other):
        x = self.base + pos
        size = STEP if pos >= START else 128
        prev = self.seq
        assert pos == 0 or self.nxt[prev] == 2*x
        pending = first, second
        threshold = self.group*2
        # Keeping an idle sequential disk also covers the peer busy case.
        if self.mode != 'next' and not pending[prev]:
            threshold = 0
        # Optional diagnostic: first start in each absolute LBA group.
        if self.mode == 'edge' and x % self.group >= size:
            threshold = 0
        # seq_start is per member. Anchor to its latest sequential run
        # rather than to the absolute volume offset. Uses KiB here only.
        if self.mode in ('relative','wide') and (x-self.start[prev]//2) % self.group >= size:
            threshold = 0
        if self.mode == 'wide' and size < STEP:
            threshold = 0
        d, ff = choose(2*x, self.nxt, (0,0), pending, threshold, self.start)
        self.ff += ff
        self.extra += ff and prev == 0 and pos != 0  # native early return would skip rd1
        if d != prev:
            self.changes += 1
            self.idle_switches += not any(pending)
            self.start[d] = 2*x
            self.seq = d
        self.nxt[d] = 2*(x+size)
        return d


def run(mode, lead, group=REGION, primer=False, record=None, **args):
    common = dict(lead=lead, region=group, **args)
    if mode == 'rr':
        return service('rr', **common)
    assert mode in ('idle','native','next','keep','edge','relative','wide')
    if mode == 'idle':
        pick = Idle(max(STEP,lead))
    else:
        pick = Sequential(mode, 0 if mode=='native' else group, primer, args.get('phase',0))

    def observe(pos, *event):
        d = pick(pos, *event)
        if pos >= START and record is not None:
            record.append(d)
        return d

    r = service('one', pick=observe, pick_primer=primer, **common)
    if mode == 'idle':
        return r
    r.update(switches=pick.changes, idle_switches=pick.idle_switches,
             failfast=pick.ff, extra_failfast=pick.extra)
    return r


def row(lead, **args):
    """Match the historical threshold and rerun with group aligned to credit."""
    group = max(STEP, lead)
    results = {m:run(m,lead,**args) for m in ('native','next','keep','rr')}
    if group != REGION:
        for mode in ('next','keep','rr'):
            results[mode+'_g'] = run(mode,lead,group,**args)
    reference = bytearray()
    results['idle'] = run('idle',lead,record=reference,**args)
    for mode in ('edge','relative','wide'):
        record = bytearray()
        primer = mode == 'wide'
        name = mode + ('_open' if primer else '_g')
        results[name] = run(mode,lead,group,primer,record,**args)
        # Compare *every* selection on the common path. All other BIOs
        # are pinned to rd0 by v2 or the short-BIO exclusion.
        assert record == reference
        assert all(results[name][k] == v for k,v in results['idle'].items())
    results['idle'].update(compared=len(reference), sha256=sha256(reference).hexdigest())
    for mode in ('next','keep','edge','relative'):
        results[mode+'_open'] = run(mode,lead,group if mode in ('edge','relative') else REGION,True,**args)
    assert len({(sum(d['sectors']),d['unused_KiB'],d['max_ahead_KiB']) for d in results.values()})==1
    return results


def suite():
    cases = dict(equal={}, slow75=dict(peer=75), slow50=dict(peer=50), slow40=dict(peer=40),
                 reversed40=dict(rate=40), reader=dict(competitor=True),
                 reader40=dict(competitor=True,peer=40), pressure=dict(pressure_at=96*M),
                 stop16=dict(stop=16*M), stop192=dict(stop=16*M+192),
                 stop256=dict(stop=START-128), stop19=dict(stop=19*M), stop32=dict(stop=32*M+64),
                 cap90=dict(cap=90), cap110=dict(cap=110), cap220=dict(cap=220),
                 cap153slow=dict(cap=153,peer=40))
    return dict(cases=cases, results={f'{name}-{lead}':row(lead,**params)
                for name,params in cases.items() for lead in LEADS},
                rotations={f'{lead}-{peer}-{mode}':[
                    [r['MiB_s'],r['rest_p99_MiB_ms'],r['switches']] for r in
                    (run(mode,lead,lead,phase=phase,peer=peer)
                     for phase in range(0,lead,128))]
                    for lead in LEADS[1:] for peer in (100,40) for mode in ('edge','relative')})


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('checks required')
    print(json.dumps(suite(), indent=1, sort_keys=True))
