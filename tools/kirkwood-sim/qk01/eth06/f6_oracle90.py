# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06 F6. Hindsight bounds on frozen window costs, no packet simulation."""

from collections import Counter, defaultdict
from statistics import median

from .f5_84.freeze import digest, pack
from .f6_ablation import KEYS, PIN
from .sustained import require


LEGACY = 'e1bd8a7cbf2d857ed1c9d83fad1febca55601758f5fdf814b4d1441d4b091f54'
LIMITS = {'cpu': None, 'strict': 0, 'slack_1us': 1000}


def _minimum(rows):
    """Minimum total over one fixed mode feasible in every row of this group."""
    common = set(rows[0]).intersection(*rows[1:])
    require(common, 'no static control')
    return min((sum(row[k] for row in rows), k) for k in common)


def _group_key(case):
    # Even this selector knows the other scenario axes in advance. It must
    # issue the same choice at all prices which occur with those exact axes.
    return tuple(tuple(f) if f else None for f in case[0]), *case[1:3], *case[4:]


def _bound(blocks, keys, slack):
    """keys[0] is the matched reference with R1 off and all fixed bits retained."""
    rows, blind = [], defaultdict(list)
    for block in blocks:
        costs = block['rows']
        ref = costs[keys[0]]['cost']
        feasible = {}
        for k in keys:
            v = costs[k]['cost']
            if slack is None or all(x <= y+slack for x, y in zip(v[1:], ref[1:], strict=True)):
                feasible[k] = v[0]
        rows.append(feasible)
        blind[_group_key(block['case'])].append(feasible)
    fixed, mode = _minimum(rows)
    pooled = sum(_minimum(group)[0] for group in blind.values())
    gains = sorted(row[mode] - min(row.values()) for row in rows)
    saving = sum(gains)
    require(fixed-saving <= pooled <= fixed, 'nested bound')
    return dict(control=keys[0], static=mode, static_ns=fixed, ideal_ns=fixed-saving,
                gain_ns=saving, percent=round(100*saving/fixed, 7),
                ns_per_window=round(saving/len(rows), 3),
                price_blind_gain_ns=fixed-pooled,
                improved=sum(x > 0 for x in gains), median_ns=median(gains),
                p95_ns=gains[(95*len(rows)-1)//100], max_ns=gains[-1])


def _r1_edges(blocks):
    """Toggle R on exactly one interface under every fixed background."""
    result = {}
    for port in (0, 1):
        bit = 1+4*port
        for off in KEYS:
            if off[bit] != '0':
                continue
            on = off[:bit]+'1'+off[bit+1:]
            counts = Counter()
            gains = []
            for block in blocks:
                a = block['rows'][off]['cost']
                b = block['rows'][on]['cost']
                gain = a[0]-b[0]
                gains.append(gain)
                if gain > 0:
                    counts['gain'] += 1
                    if all(x <= y for x, y in zip(b[1:], a[1:], strict=True)):
                        counts['safe_gain'] += 1
                elif gain < 0:
                    counts['loss'] += 1
            result[off+'->'+on] = dict(gain=counts['gain'], loss=counts['loss'],
                                        tie=gains.count(0), safe_gain=counts['safe_gain'],
                                        sum_ns=sum(gains), min_ns=min(gains), max_ns=max(gains))
    return result


def _study(blocks, active=(0, 1)):
    out = dict(n=len(blocks), distinct=len({repr(b['case']) for b in blocks}),
               price_blind_groups=len({_group_key(b['case']) for b in blocks}))
    for n in ('0', '1'):
        keys = sorted(k for k in blocks[0]['rows'] if all(k[4*p] == n for p in active))
        require(len(keys) == 4**len(active), 'RX/TX design')
        groups = defaultdict(list)
        for k in keys:
            groups['tx_'+''.join(k[4*p+2] for p in active)].append(k)
        groups['joint'] = keys
        scope = out['napi_'+n*len(active)] = {}
        for name, modes in groups.items():
            scope[name] = {limit:_bound(blocks, modes, slack) for limit, slack in LIMITS.items()}
        subsets = defaultdict(list)
        for b in blocks:
            subsets[b['case'][3]].append(b)
        scope['joint_within_price'] = {
            price:dict(n=len(group), **_bound(group, keys, None))
            for price, group in subsets.items()}
    if len(active) == 2:
        out['r1_edges'] = _r1_edges(blocks)
    return out


def reduce(before, after, isolated):
    """Process only archived matched cells, retaining old duplicate positions."""
    require(len(before) == len(after) == 364 and len(isolated) == 60, 'case counts')
    require(digest(pack(before)) == LEGACY and digest(pack(after+isolated)) == PIN, 'cell drift')
    return dict(
        schema='eth06-f6-oracle-90-v1',
        units='ns of simulated busy CPU per window or summed over rows. Positive gain saves CPU.',
        objective='Minimize sum of CPU. One fixed mode vs hindsight per complete window, zero decision cost.',
        limits='cpu unrestricted. strict and slack_1us cap each non-CPU coordinate against control per row.',
        control='Joint RX/TX off, or RX off at specified TX bits. NAPI held constant throughout.',
        blind='Choose per group of identical axes except price. Other axes known. Existing price support only.',
        sensitivity='Within-price static recomputed separately. Percent denominator is the applicable static sum.',
        contrasts='R1 edges toggle only one RX bit. safe_gain requires lower CPU and no higher non-CPU cost.',
        caveat='Scenario counts are not probabilities. This bound does not cover within-window switching.',
        before=_study(before), after=_study(after),
        isolated_after={'GE'+str(p):_study([b for b in isolated if b['case'][0][p]], (p,))
                        for p in (0, 1)})
