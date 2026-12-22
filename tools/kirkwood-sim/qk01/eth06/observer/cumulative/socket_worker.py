# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline paired worker CPU reduction for per-message reuse on top of direct.

The caller authenticates manifests, arm/profile assignments and the frozen
randomized order before using this arithmetic adapter. No transport or gate.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import mean, median

from eth06.observer.cumulative import decision, deferred, session

LABEL = {'A': 'direct', 'B': 'both'}
UTILITY_US = (19700, 39400, 59100, 98500)
DESIGN_SHA256 = 'a612108207ae17e5852e172087d70d5a8e4886f438e67f987afb10ef767b748c'
ORDER = ('AB', 'BA', 'AB', 'AB', 'BA', 'BA')
GROSS_NS = 46162980
DOSE = 5


SUPPLEMENT_SHA256 = '46ef723b1abb73c608a4c330301116ce158d80ed0187ed784b654d3d0e803c93'


def _validate(rows, order, *, resumed=False):
    if (type(order) is not list or len(order) != 6 or
            any(type(x) is not str or x not in ('AB', 'BA') for x in order)
            or order.count('AB') != 3):
        raise ValueError('need six predeclared balanced orders')
    if tuple(order) != ORDER:
        raise ValueError('not the predeclared draw')
    if type(rows) is not list or len(rows) != 12:
        raise ValueError('need all twelve chronological sessions')
    seen = set()
    grouped = {arm: [] for arm in LABEL.values()}
    for i, row in enumerate(rows):
        if type(row) is not dict:
            raise ValueError('invalid session')
        name = LABEL[order[i//2][i%2]]
        suffix = 'r2-' if resumed and i >= 6 else ''
        if row.get('session_id') != f'sys01-s1-e08-socket-five-{suffix}p{i//2+1:02d}-{i%2+1}':
            raise ValueError('unexpected session id')
        pin = row.get('manifest_sha256')
        if (row.get('arm') != name or type(row.get('pair')) is not int
                or row['pair'] != i//2+1 or type(pin) is not str
                or not re.fullmatch('[0-9a-f]{64}', pin) or pin == '0'*64 or pin in seen):
            raise ValueError('wrong pair, treatment, order or manifest')
        seen.add(pin)
        if (row.get('custody') is not True or row.get('service') is not True
                or type(row.get('worker_hz')) is not int or row['worker_hz'] != 100
                or row.get('digests') != [deferred.ZERO]*DOSE):
            raise ValueError('unverified custody, service, tick rate or payloads')
        obs = session.measure(DOSE, row.get('boundaries'), row.get('spans'))
        if obs['missing_boundaries']:
            raise ValueError('missing interior boundary')
        grouped[name].append(obs)
    return grouped


def _contrast(grouped, part):
    direct, both = ([r[part] for r in grouped[k]] for k in ('direct', 'both'))
    n = direct[0]['count']
    deltas = [10*(a['worker_ticks']-b['worker_ticks'])/n for a,b in zip(direct,both,strict=True)]
    mid = median(deltas)
    return dict(gets_per_session=n, ms_per_get=deltas, mean=mean(deltas), median=mid,
                mad=median(abs(x-mid) for x in deltas), mean_ms_per_mib=mean(deltas)/49,
                truncation_only_abs_lt_ms_per_get=40/n)


def reduce_pairs(rows, order):
    """Return descriptive sections and exact inference only on the total contrast."""
    return _calculate(_validate(rows, order), order)


def reduce_supplement(rows, order, contract_path):
    """Check the original six manifests and six new IDs before any arithmetic."""
    raw = Path(contract_path).read_bytes()
    if sha256(raw).hexdigest() != SUPPLEMENT_SHA256:
        raise ValueError('unrecognized supplementary plan')
    plan = json.loads(raw, object_pairs_hook=_unique)
    grouped = _validate(rows, order, resumed=True)
    if plan['order'] != order or plan['original_design_sha256'] != DESIGN_SHA256:
        raise ValueError('parent mismatch')
    for row, frozen in zip(rows[:6], plan['frozen_prefix'], strict=True):
        if any(row[k] != frozen[k] for k in ('session_id', 'manifest_sha256')):
            raise ValueError('changed prefix')
    for row, assigned in zip(rows[6:], plan['tail_sessions'], strict=True):
        if (row['manifest_sha256'] == plan['excluded_manifest_sha256']
                or any(row[k] != assigned[k] for k in ('session_id', 'arm', 'pair'))):
            raise ValueError('excluded or misplaced observation')
    result = _calculate(grouped, order)
    gains = result['direct_minus_both']['cumulative']['ms_per_get']
    result.update(schema='sys01-socket-worker-supplement-v1',
                  supplement_sha256=SUPPLEMENT_SHA256,
                  parent_verdict='interrupted',
                  interpretation='Supplementary only. The 20-order test is a nominal reference after interruption.',
                  confirmatory_verdict=None,
                  descriptive_mean_ms_per_get=dict(
                      original_pairs=mean(gains[:3]), resumed_pairs=mean(gains[3:]),
                      by_order={k:mean(x for x,o in zip(gains,order,strict=True) if o == k)
                                for k in ('AB','BA')}))
    return result


def _calculate(grouped, order):
    totals = {arm: [r['cumulative']['worker_ticks'] for r in sessions]
              for arm,sessions in grouped.items()}
    # decision.decide's positional inputs are arithmetic minuend and subtrahend.
    # No historical treatment names are accepted or rewritten in the receipts.
    decisions = [decision.decide(order, totals['direct'], totals['both'], DOSE, threshold)
                 for threshold in UTILITY_US]
    return dict(schema='sys01-socket-worker-v1', orientation='direct_minus_both',
                design_sha256=DESIGN_SHA256, origin='arithmetic_only_unattested',
                mapping=dict(LABEL), orders=list(order), worker_ticks=totals,
                local_only={k:v for k,v in decisions[0].items() if k != 'utility'},
                sensitivity=[d['utility'] for d in decisions],
                direct_minus_both={part:_contrast(grouped,part)
                                   for part in ('cumulative','first','steady')},
                scope='user+system between boundaries; only cumulative is primary',
                external_reference=dict(mem02_stock_gross_repeated_pair_sum_ns=GROSS_NS,
                                        used_for_decision=False),
                service_decision=None, throughput_decision=None, promotion=None,
                fit_allowed=False, authorizes_load=False)


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def verify_design(path):
    data = path.read_bytes()
    if sha256(data).hexdigest() != DESIGN_SHA256:
        raise ValueError('unrecognized design')
    plan = json.loads(data,object_pairs_hook=_unique)
    if (tuple(plan['order']) != ORDER or plan['arm'] != LABEL or
            tuple(plan['utility_scenarios_us_per_get']) != UTILITY_US or
            plan['gets_per_arm'] != DOSE or plan['draw_index_zero_based'] != 4 or
            sha256(Path(decision.__file__).read_bytes()).hexdigest() != plan['decision_sha256']):
        raise ValueError('design mismatch')
    return plan['order']


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('observations',type=Path)
    p.add_argument('design',type=Path, help='predeclared socket-five-design.json')
    p.add_argument('--supplement',type=Path, help='explicitly use the separate 3+3 protocol')
    args = p.parse_args()
    order = verify_design(args.design)
    rows = json.loads(args.observations.read_bytes(),object_pairs_hook=_unique)
    result = reduce_pairs(rows, order) if args.supplement is None else reduce_supplement(rows, order, args.supplement)
    print(json.dumps(result,sort_keys=True, indent=2, allow_nan=False))
