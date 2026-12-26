# SPDX-License-Identifier: GPL-3.0-or-later
"""One-shot ETH-T0 review by mother session, with no machine or network I/O.

The caller supplies the plan from the verified forecast bytes and the trusted
freeze commit. The custodian verifies the time order, profile, boot identities,
raw receipts and aliases, and persists the spent ledger across invocations.
A clean ledger alone cannot prove freshness or make a reserve independent.
"""
from itertools import combinations
from math import isfinite
import re
from statistics import mean, median, pstdev
from sys import float_info

from calibration import fields, require, sha, token

SUFFIX = dict(development='dev', calibration='cal', validation='val', reserve='res')
FAILURES = ('interrupted', 'invalid', 'unstarted')

# Source manifests already opened under wiki/docs/testing/evidence/eth06.
# Reject even if a fresh parent is supplied. B maintains the wider private ledger.
HISTORICAL = {
    # f5-score-v1/observations and rx-score-v1/projection
    'eth06-f5-r1': '96de8f4b770fadf297a8f413d85bd9a7b23b356e4c71c1c6f865e33f9e29e61c',
    'eth06-f5-rx-r2': '30abc2994a9b146a31746f9209a16ef22d1617bdc9290d9cef8ed7e44733b8d9',
    # turn83-v1/dual-h3, including the admission stop and the spent F4-R
    'dual-83f': '4e0d29cdffe3cdc754c7be5ed1145af5e0b2c5fc31c9b316495118d570326ebd',
    'dual-83g': '07fda53c1fcec17d5ab36293db28cacf34a51749618511d1b2659f8079b302d4',
    # turn84-v1
    'ladder-84': '59b1a7d90e3dfc4fc14dc3c5ebda1a8f352f5c1b3c5ac55130edb1deb5d5c523',
    'plateau-84a': '1a2750d51a2fe3b1910b6e22c3a374703f94bd56b9987002b6ddb3e107274237',
    'admission-84b': '4d2d5a91ed7cd0d7772e52897fefa7b22b0dcad5df0e8bb2e22814558e5dc929',
    'qd84': 'd7b41afce591b148d8595e02a8186dc5f779411414b3d428a7a72b47a9e6a533',
}


def _ledger(seen):
    if seen is None:
        seen = dict(parents=[], boots=[], receipts=[])
    fields(seen, ('parents', 'boots', 'receipts'))
    result = {}
    for key, items in seen.items():
        check = token if key == 'parents' else sha
        require(type(items) is list, 'ledger list')
        result[key] = {check(x) for x in items}
        require(len(result[key]) == len(items), 'duplicate ledger item')
    return result


def _index(rows, key):
    require(type(rows) is list and rows, 'expected nonempty rows')
    result = {}
    for row in rows:
        require(type(row) is dict and key in row, 'missing identifier')
        name = token(row[key])
        require(name not in result, 'duplicate ' + key)
        result[name] = row
    return result


def _text(value):
    require(type(value) is str and value.strip(), 'expected nonempty text')


def _number(x):
    require(type(x) in (int, float) and 0 <= x <= float_info.max,
            'expected finite nonnegative number')


def validate_plan(plan, seen=None):
    """Check all allocations before any measurements. Return the plan unchanged."""
    fields(plan, ('schema', 'profile_sha256', 'units', 'sessions'))
    require(plan['schema'] == 'eth06-t0-plan-v1', 'plan version')
    sha(plan['profile_sha256'])
    units = plan['units']
    require(type(units) is dict and units, 'missing units')
    for key, unit in units.items():
        token(key)
        _text(unit)
    used = _ledger(seen)['parents']
    splits = set()
    for parent, session in _index(plan['sessions'], 'parent').items():
        fields(session, ('parent', 'split', 'cases'))
        split = token(session['split'])
        require(split in SUFFIX and re.fullmatch(r'eth06-t0-[1-9][0-9]*-' + SUFFIX[split], parent),
                'expected prospective ETH-T0 parent assigned to this split')
        require(parent not in used, 'spent parent')
        splits.add(split)
        for name, case in _index(session['cases'], 'id').items():
            fields(case, ('id', 'metrics'))
            require('f4-r' not in name.lower() and not name.lower().startswith(tuple(HISTORICAL)),
                    'historical case')
            metrics = case['metrics']
            require(type(metrics) is dict and metrics and metrics.keys() <= units.keys(),
                    'metrics without units')
            for prediction in metrics.values():
                require(type(prediction) is dict, 'expected prediction')
                bounded = 'low' in prediction or 'high' in prediction
                keys = ('point', 'baseline', 'low', 'high') if bounded else ('point', 'baseline')
                fields(prediction, keys)
                for value in prediction.values():
                    _number(value)
                if bounded:
                    require(prediction['low'] <= prediction['point'] <= prediction['high'],
                            'interval excludes point')
    require({'calibration', 'validation', 'reserve'} <= splits, 'missing independent split')
    return plan


def _errors(estimate, actual):
    signed = estimate - actual
    pct = 100 * (signed / actual) if actual else None
    require(pct is None or isfinite(pct), 'relative error overflow')
    return dict(signed=signed, absolute=abs(signed), relative_pct=pct)


def _case(spec, row):
    status = row.get('status')
    if status in FAILURES:
        fields(row, ('id', 'status', 'reason'))
        _text(row['reason'])
        return dict(row)
    fields(row, ('id', 'status', 'values', 'missing_reason'))
    require(status == 'complete', 'unknown outcome')
    values, reasons = row['values'], row['missing_reason']
    fields(values, spec['metrics'])
    fields(reasons, [k for k, v in values.items() if v is None])
    results = {}
    for key, pred in spec['metrics'].items():
        value = values[key]
        if value is None:
            _text(reasons[key])
            results[key] = dict(actual=None, missing_reason=reasons[key])
            continue
        _number(value)
        point, base = (_errors(pred[name], value) for name in ('point', 'baseline'))
        covered = pred['low'] <= value <= pred['high'] if 'low' in pred else None
        results[key] = dict(actual=value, point=point, baseline=base, covered=covered,
                            gain_abs=base['absolute'] - point['absolute'])
    return dict(id=row['id'], status=status, metrics=results)


def _accuracy(pairs, model):
    errors = [result[model] for pred, result in pairs]
    absolute = [e['absolute'] for e in errors]
    percentages = [abs(e['relative_pct']) for e in errors if e['relative_pct'] is not None]
    # Avoid labelling ties as either correct rankings or inversions.
    comparable = inversions = 0
    for (p, x), (q, y) in combinations(pairs, 2):
        if p[model] != q[model] and x['actual'] != y['actual']:
            comparable += 1
            inversions += (p[model] < q[model]) != (x['actual'] < y['actual'])
    typical = median(absolute) if absolute else None
    require(typical is None or isfinite(typical), 'median overflow')
    return dict(mae=mean(absolute) if absolute else None,
                median_abs=typical,
                signed_sd=pstdev(e['signed'] for e in errors) if len(errors) >= 2 else None,
                max_abs=max(absolute, default=None), relative_n=len(percentages),
                mape_pct=mean(percentages) if percentages else None,
                comparable_pairs=comparable, inversions=inversions)


def _summary(unit, rows):
    pairs = [(pred, result) for pred, result in rows if result and result['actual'] is not None]
    failed = sum(result is None for pred, result in rows)
    intervals = [result['covered'] for pred, result in pairs if result['covered'] is not None]
    return dict(unit=unit, planned=len(rows), observed=len(pairs), failed=failed,
                missing=len(rows) - len(pairs) - failed, coverage=len(pairs) / len(rows),
                point=_accuracy(pairs, 'point'), baseline=_accuracy(pairs, 'baseline'),
                interval_planned=sum('low' in pred for pred, result in rows),
                interval_observed=len(intervals), interval_covered=sum(intervals),
                interval_coverage=sum(intervals) / len(intervals) if intervals else None)


def score(plan, observations, *, forecast_sha256, freeze_commit, seen=None):
    """Review delivered sessions independently. Pass the returned seen to the next review."""
    validate_plan(plan)
    ledger = _ledger(seen)
    fields(observations, ('schema', 'forecast_sha256', 'freeze_commit', 'profile_sha256', 'sessions'))
    require(observations['schema'] == 'eth06-t0-observations-v1', 'observation version')
    require(re.fullmatch('[a-f0-9]{40}', token(freeze_commit)), 'full freeze commit')
    pins = dict(forecast_sha256=sha(forecast_sha256), freeze_commit=freeze_commit,
                profile_sha256=plan['profile_sha256'])
    require(all(observations[k] == v for k, v in pins.items()), 'wrong freeze or profile')
    delivered = _index(observations['sessions'], 'parent')
    planned = _index(plan['sessions'], 'parent')
    require(delivered.keys() <= planned.keys(), 'unexpected session')
    sessions = []
    for parent, session in planned.items():
        if parent not in delivered:
            continue
        block = delivered[parent]
        fields(block, ('parent', 'boot_sha256', 'receipt_sha256', 'cases'))
        boot, receipt = sha(block['boot_sha256']), sha(block['receipt_sha256'])
        require(receipt not in HISTORICAL.values(), 'historical receipt')
        for key, value in (('parents', parent), ('boots', boot), ('receipts', receipt)):
            require(value not in ledger[key], 'spent ' + key)
            ledger[key].add(value)
        specs = _index(session['cases'], 'id')
        actual = _index(block['cases'], 'id')
        require(actual.keys() == specs.keys(), 'incomplete or unexpected cases')
        cases, cells = [], {}
        for case_id, spec in specs.items():
            row = _case(spec, actual[case_id])
            cases.append(row)
            for name, pred in spec['metrics'].items():
                cells.setdefault(name, []).append((pred, row.get('metrics', {}).get(name)))
        metrics = {name: _summary(plan['units'][name], rows) for name, rows in cells.items()}
        sessions.append(dict(parent=parent, split=session['split'], boot_sha256=boot,
                             receipt_sha256=receipt, cases=cases, metrics=metrics))
    return dict(schema='eth06-t0-score-v1', **pins, fit_allowed=False, promotion=False,
                sessions=sessions, pending=[p for p in planned if p not in ledger['parents']],
                seen={k: sorted(v) for k, v in ledger.items()})
