# SPDX-License-Identifier: GPL-3.0-or-later
"""ASYM-01. Descriptor phases, fixed arrival replay and identifiability checks."""
from collections import Counter
from fractions import Fraction
from itertools import product, accumulate
from pathlib import Path
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
DATA = SIM.parents[1] / 'wiki/docs/testing/evidence/eth06'
sys.path[:0] = [str(HERE), str(SIM / 'qk01')]
from eth06.f6_partial94 import reduce_partial
from txdma.replay import shape
import budget


def require(test):
    if not test:
        raise ValueError("invalid credit replay")


def reclaim(tails, ready, policy):
    """Fixed snapshot. Each True marks the last descriptor of an SKB."""
    require(0 <= ready <= len(tails) and policy in ('64', '80', 'finish'))
    used = min(ready, 80 if policy == '80' else 64)
    if policy == 'finish' and used == 64 and not any(tails[:used]):
        while used < min(80, ready) and not tails[used - 1]:
            used += 1
    return used, sum(tails[:used])


def geometry():
    policies = ('64', '80', 'finish')
    counts = {}
    for tso, offset in product((1, 16, 22, 32, 40, 46), (0, 8, 1024, 2048, 4088)):
        sizes = list(map(len, shape(tso=tso, offset=offset)))
        ends = set(accumulate(sizes))
        n = sum(sizes)
        tails = [i in ends for i in range(1, n+1)]
        tally = Counter(phases=n, no_release=0, saved_first=0, futile=0)
        # One complete period outstanding, all done, every possible start.
        for start in range(n):
            seq = tails[start:] + tails[:start]
            a, b, c = [reclaim(seq, n, k) for k in policies]
            require(a[0] <= c[0] <= b[0] and c[1] <= b[1])
            tally['no_release'] += a[1] == 0
            tally['saved_first'] += a[1] == 0 and c[1] > 0
            tally['futile'] += c[0] > a[0] and c[1] == 0
        # Long continuous stream. Count useful reclaim passes only.
        for k in policies:
            pending = tails * 128
            i = steps = lost = 0
            while i < len(pending):
                batch = pending[i:i+80]
                used, freed = reclaim(batch, len(batch), k)
                steps += 1
                lost += used >= 64 and freed == 0
                i += used
            tally[k] = dict(passes=steps, full_without_release=lost)
        counts[f'{tso}-{offset}'] = dict(lengths=sizes, results=dict(tally))
        if (tso, offset) == (32, 0):
            require(sizes == [75, 32] and tally['no_release'] == 11)
            control = {str(r): {k:reclaim(tails,r,k) for k in policies}
                       for r in (0, 63, 64, 65, 74, 75, 76, 80, 107)}
            require(control['74']['finish'] == (74,0))
            require(control['107']['finish'] == (75,1))
    return dict(control=control, shapes=counts)


def rank(rows):
    basis = {}
    for row in rows:
        v = list(map(Fraction, row))
        for i in range(len(v)):
            if not v[i]:
                continue
            if i not in basis:
                basis[i] = [x/v[i] for x in v]
                break
            v = [x-v[i]*y for x,y in zip(v,basis[i])]
    return len(basis)


def evidence():
    pins = {}
    def get(name):
        blob = (DATA / (name+'.json')).read_bytes()
        pins[name] = hashlib.sha256(blob).hexdigest()
        return json.loads(blob)

    t0 = get('t0-85-v1/observed')
    r4 = get('val-94-v1/validation')
    groups = {'85': [(w['index'],w['bank']['totals']) for w in t0['windows']
                     if w.get('bank') and w['status']=='complete'],
              '94': [(w['case'],w['internal']) for w in r4['cases']]}
    cols = ('polls','rx_desc','tx_desc','ie_normal','refill_ok','rx_map_ok','unmap_rx')
    samples = json.loads((DATA.parent/'asym01-crediti/v1/polls.json').read_bytes())
    matrices = {}
    for turn, cases in groups.items():
        rows = []
        for label,b in cases:
            require(b['ie_missing_skb'] == b['ie_forced'] == 0 and
                    b['xmit'] == b['ie_normal'])
            require(b['refill_fail'] == 0 and b['rx_desc'] == b['refill_ok'])
            sample = samples[f'{turn}-{label}']
            hist = Counter(row[2] for row in sample['rows'])
            require(sample['seen'] == b['polls'] and max(hist) <= 64)
            require([row[0] for row in sample['rows']] == list(range(1,b['polls']+1,97)))
            rows.append(dict(case=label, sample_n=sum(hist.values()), tx_hist=dict(hist), counts=[b[k] for k in cols],
                             repoll=b['repoll'], upper_complete_tail=min(
                                 b['repoll'], b['tx_desc']//64),
                             peak=b['peak'], stops=b['stops']))
        mat = [r['counts'] for r in rows]
        matrices[turn] = dict(columns=cols, rows=rows, rank=rank(mat),
                              reduced_rank=rank([r[:4] for r in mat]))
    stamps85 = get('cache-91-v1/clocks85')
    clock_pairs = Counter()
    for window in stamps85['rows']:
        if window['included']:
            clock_pairs.update(window['pair_ns'])
    require(clock_pairs == {'140':139})
    timing = get('freeze-89-v1/clock')
    stamps = timing['ordered']
    require(timing['columns'] == ['offset_ns','elapsed_ns','target_packets','work_done'])
    prices = json.loads((SIM/'profiles/costs.json').read_bytes())['values']
    tests = []
    for p,r in zip(prices['poll_base'], prices['rx_frame']):
        tests.append(dict(base=p, rx=r, conflicts=sum(p+r*w > d for _,d,_,w in stamps)))
    span = dict(n=len(stamps), shortest=min(d for _,d,_,_ in stamps),
                min_ratio_ns=min(d/w for _,d,_,w in stamps if w), tests=tests,
                marked_ns=sum(d for _,d,_,_ in stamps))
    partial = reduce_partial(get('char-94-v1/cost'))
    require(not partial['fit_allowed'] and len(partial['rows']) == 50)
    bins = [{k:v for k,v in row.items() if k in
             ('position','direction','unit','bins','mode','profile')}
            for row in partial['rows'] if row['bins']]
    return dict(pins=pins, clock_pairs=clock_pairs, matrices=matrices, elapsed=span,
                missing=partial['missing'], partial=bins, fit_allowed=False)


def sweep():
    # 512 data frames serialized at 1 Gbit/s. Additional idle per group.
    # TX runs in the opposite direction. Completion notices batch 1 or 2 SKBs.
    sizes = [len(b) for b in shape()]
    rows = []
    for group,gap,phase,initial,batch in product((8,16,24,32),(0,64000,191971),
            (0,48000,144000),(0,750000,1100000,1400000), (1,2)):
        if not gap and group != 16:
            continue
        ev = [(phase+i*12304+(i//group)*gap,'data') for i in range(512)]
        # TX synthetic service clock. 46 MTU slots per pair incl. short tail.
        for i in range(8):
            for j,n in enumerate(sizes):
                dt = (32 if j==0 else 46) if batch == 1 else 46
                date = (46*i+dt)*12304
                ev.extend([(date,'tx')]*(n-1)+[(date,'last')])
        # Preserve descriptor order on equal dates.
        ev.sort(key=lambda pair: pair[0])
        variants = dict(ref={}, early=dict(early=32), tx80=dict(tx=80),
                        lot16=dict(early=16), hysteresis=dict(early=32,hysteresis=True),
                        finish=dict(finish=True), guard=dict(finish='guard'))
        results = {}
        for label, params in variants.items():
            r = budget.simulate(ev, initial=initial, audit=True, **params)
            results[label] = {k:v for k,v in r.items() if k not in
                              ('ns','calls','exhausted','end_ns')}
        # Refill all after a full RX budget is already part of REF.
        # With one queue, 16-success turns and debt starting at zero,
        # 32 -> 16 is exactly early32 in the absence of failures.
        rows.append(dict(group=group,gap=gap,phase=phase,initial=initial,
                         batch=batch,results=results))
    return rows


def summary(rows):
    out = {}
    for variant in ('early','lot16','hysteresis','tx80','finish','guard'):
        tally = Counter()
        for row in rows:
            a = row['results']['ref']
            b = row['results'][variant]
            x,y = 'first_overrun_ns' in a,'first_overrun_ns' in b
            tally['both_fail' if x and y else 'rescued' if x else
                  'new_fail' if y else 'paired'] += 1
            if x or y:
                continue
            for key in ('peak','below16_ns','first_rx_return_max_ns','first_mac_return_max_ns','transitions','poll_p95_ns','poll_max_ns',
                        'tx_wait_max_ns','rx_wait_max_ns','repoll','cpu_model_ns'):
                tally[key + ('_up' if b[key]>a[key] else '_down' if b[key]<a[key]
                             else '_same')] += 1
            tally.update(b['audit'])
            tally['ref_switches'] += a['audit'].get('switches',0)
            tally['delta_ns'] += b['cpu_model_ns']-a['cpu_model_ns']
            tally['ref_turns'] += a['transitions']
            tally['variant_turns'] += b['transitions']
            tally['ref_no_release'] += a['audit'].get('no_release', 0)
            tally['ref_ready'] += a['audit'].get('tail_ready', 0)
            tally['ref_polls'] += a['repoll']+a['irq_model']
            tally['poll_change'] += b['repoll']+b['irq_model']-a['repoll']-a['irq_model']
        out[variant] = dict(tally)
    return out


def main():
    rows = sweep()
    baseline = budget.simulate(budget.trace('pressure'), initial=750000)
    early = budget.simulate(budget.trace('pressure'), initial=750000,early=32)
    ctrl = [(i*500000,'data') for i in range(128)]
    require(budget.simulate(ctrl) == budget.simulate(ctrl, early=32))
    require([baseline['peak'],early['peak']] == [122,110])
    return dict(archive=evidence(), tso=geometry(), paired=summary(rows),
                by_initial={k:summary([r for r in rows if r['initial']==k])
                            for k in sorted({r['initial'] for r in rows})},
                first_replay=[128-v['peak'] for v in (baseline,early)],
                sweep_sha256=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest())


if __name__ == '__main__':
    print(json.dumps(sweep() if sys.argv[1:] == ['--rows'] else main(),
                     allow_nan=False, sort_keys=True, indent=2))
