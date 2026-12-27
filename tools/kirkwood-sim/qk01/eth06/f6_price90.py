# SPDX-License-Identifier: GPL-3.0-or-later
"""Profile sensitivity of 111/111 against 000/000, from the frozen cells only."""
from collections import Counter, defaultdict
from itertools import permutations

from .f5_84.freeze import digest, pack
from .f6_ablation import FIELDS, ON, OFF
from .f6_factor import PRICES
from .f6_tails90 import PINS, TIME_NS, distribution, label
from .sustained import require


def partition(design):
    """Use the expanded design, so duplicated legacy controls never gain weight in a panel."""
    by_shape = defaultdict(dict)
    for i, block in enumerate(design, 1):
        case = block['case']
        price = case[3]
        group = by_shape[pack(case[:3]+case[4:])]
        require(price in PRICES and price not in group, 'duplicate or unknown profile')
        group[price] = i
    panels, extra = [], defaultdict(list)
    for group in by_shape.values():
        if group.keys() == PRICES.keys():
            panels.append(group)
            continue
        for price, i in group.items():
            initial, missed, hold, width, compressed = design[i-1]['case'][4:]
            variant = ('heads' if initial else 'missed' if missed else 'hold' if hold
                       else 'TSO8' if width == 8 else 'ACK2' if not compressed else None)
            require(variant is not None, 'incomplete base geometry')
            extra[price+'_'+variant].append(i)
    return panels, extra


def losses(deltas, ids):
    neg = [i for i in ids if max(deltas[i]) > 0]
    cpu = [(i, deltas[i][0]) for i in neg]
    service = [(i, max(deltas[i][1:3]+deltas[i][4:])) for i in neg]
    return dict(n=len(ids), loss=len(neg), pct=100*len(neg)/len(ids), ids=neg,
                tie=sum(label(deltas[i]) == 'tie' for i in ids),
                cpu_gain_on_loss=sum(d < 0 for _, d in cpu),
                cpu_loss_ns=distribution([(i, d) for i, d in cpu if d > 0]),
                service_loss_ns=distribution([(i, d) for i, d in service if d > 0]),
                service_loss_ge_ns=[sum(d >= t for _, d in service) for t in TIME_NS],
                loss_counts={k: sum(deltas[i][j] > 0 for i in neg)
                             for j, k in enumerate(FIELDS)})


def intersection(signatures):
    result = {}
    for a, b in permutations(PRICES, 2):
        result[a+'>'+b] = dict(
            persisted=sum(a in s and b in s for s in signatures),
            cleared=sum(a in s and b not in s for s in signatures),
            appeared=sum(a not in s and b in s for s in signatures))
    return result


def profile(batch, panels, extra):
    by_price = defaultdict(list)
    deltas = {}
    for i, block in enumerate(batch, 1):
        rows = block['rows']
        by_price[block['case'][3]].append(i)
        deltas[i] = [x-y for x, y in zip(rows[ON]['cost'], rows[OFF]['cost'], strict=True)]
    signatures = []
    geometry = []
    for group in panels:
        require(len({pack(batch[i-1]['rows'][OFF]['cost']) for i in group.values()}) == 1,
                'profile changed reference')
        require(len({pack(batch[i-1]['case'][:3]+batch[i-1]['case'][4:])
                     for i in group.values()}) == 1, 'profile changed geometry')
        affected = [price for price in PRICES if label(deltas[group[price]]) == 'loss']
        signatures.append(affected)
        flows, rate, phase = batch[group['neutral']-1]['case'][:3]
        geometry.append(dict(flows=flows, MiB_s_each=rate, phase_half=phase,
                             ids=group, losses=affected))
    return dict(
        all_profiles={p: losses(deltas, ids) for p, ids in by_price.items()},
        panel={p: losses(deltas, [group[p] for group in panels]) for p in PRICES},
        signatures=dict(Counter('+'.join(s) or 'none' for s in signatures)),
        intersections=intersection(signatures), geometry=geometry,
        incomplete={k: losses(deltas, ids) for k, ids in extra.items()})


def reduce(before, after):
    require(len(before) == len(after) == 364, 'paired simultaneous blocks only')
    for revision, batch in [('before', before), ('after', after)]:
        require(digest(pack(batch)) == PINS[revision], 'matrix or order drift '+revision)
    panels, extra = partition(after)
    require(len(panels) == 56 and len(extra) == 6 and all(len(g) == 14 for g in extra.values()),
            'invalid design')
    return dict(schema='eth06-profile90-v1', input_sha256=PINS, fit_allowed=False,
                profile_axes=['rx_ns', 'tx_ns', 'fill16_ns', 'drain32_ns', 'eligible_every_n'],
                profiles=PRICES, service_thresholds_ns=TIME_NS,
                scope='111/111 minus 000/000. ID as in freeze-89-v1. Any increase is loss.',
                severity='Positive deltas only. Service is max within case excluding CPU and drain horizon. First max ID, median, nearest rank p95.',
                panel_design='56 complete geometries, 5 profiles each. Profiles may change eligibility as well as cost.',
                incomplete_design='84 rows identified by expanded design. TSO8 and ACK2 collapse onto the legacy control. No five-profile comparison.',
                before=profile(before, panels, extra), after=profile(after, panels, extra))
