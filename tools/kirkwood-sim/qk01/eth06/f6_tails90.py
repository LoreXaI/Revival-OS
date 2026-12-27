# SPDX-License-Identifier: GPL-3.0-or-later
"""Distribution of paired differences in the saved F6 grid. No simulation or fit."""
from collections import Counter
from statistics import median

from .f5_84.freeze import digest, pack
from .f6_ablation import FIELDS, OFF, ON
from .ports import percentile
from .sustained import require

# SHA-256 of the simultaneous blocks in freeze-89-v1/comparison.json.
PINS = {
    'before': 'e1bd8a7cbf2d857ed1c9d83fad1febca55601758f5fdf814b4d1441d4b091f54',
    'after': 'c3cb3dcab9dc139ffa3fb1900c2005fa3242d3acd96b7d8583c30a4d011c92c7',
}
MASKS = {'101/110': '001/010', '110/101': '010/001'}
TIME_NS = (1000, 10000, 100000, 1000000)
CPU_PERMILLE = (1, 10)


def distribution(pairs):
    """Magnitude conditional on a strictly positive or negative difference."""
    if not pairs:
        return None
    values = [value for _, value in pairs]
    largest = max(values)
    return dict(median=median(values), p95=percentile(values), maximum=largest,
                first_max_id=next(i for i, v in pairs if v == largest))


def magnitude(entries):
    # ID, |delta|, per-cell comparator. Keep the two quantiles independent.
    return dict(n=len(entries),
                ns=distribution([(i, d) for i, d, _ in entries]),
                pct=distribution([(i, d*100/b) for i, d, b in entries]),
                ge_ns=[sum(d >= t for _, d, _ in entries) for t in TIME_NS],
                ge_permille=[sum(d*1000 >= r*b for _, d, b in entries) for r in CPU_PERMILLE])


def metric(deltas, base):
    require(len(deltas) == len(base) and all(b > 0 for b in base), 'invalid denominator')
    rows = list(enumerate(zip(deltas, base, strict=True), 1))
    return dict(tie=deltas.count(0),
                gain=magnitude([(i, -d, b) for i, (d, b) in rows if d < 0]),
                loss=magnitude([(i, d, b) for i, (d, b) in rows if d > 0]))


def label(row):
    if any(v > 0 for v in row):
        return 'loss'
    return 'gain' if any(row) else 'tie'


def signs(old, new):
    # Zeros are ties. Count direction reversals separately from loss of effect.
    shifts = Counter()
    flipped = []
    for i, (a, b) in enumerate(zip(old, new, strict=True), 1):
        shifts[a+'>'+b] += 1
        if a != b and 'tie' not in (a, b):
            flipped.append(i)
    return dict(transitions=dict(shifts), reversal_ids=flipped)


def compare(blocks, candidate, control):
    base = [b['rows'][control]['cost'] for b in blocks]
    rows = [[x-y for x, y in zip(b['rows'][candidate]['cost'], ref, strict=True)]
            for b, ref in zip(blocks, base, strict=True)]
    classes = [label(row) for row in rows]
    metrics = {k: metric([r[j] for r in rows], [r[j] for r in base])
               for j, k in enumerate(FIELDS)}

    # Count windows once per threshold, regardless of overlapping service metrics.
    # busy is CPU and end includes drain. Both stay outside the service thresholds.
    service = [r[1:3]+r[4:] for r in rows]
    return dict(outcomes={k: classes.count(k) for k in ('gain', 'tie', 'loss')},
                frontier=sum(candidate in b['front'] for b in blocks),
                service_loss_ge_ns=[sum(max(v) >= t for v in service) for t in TIME_NS],
                service_gain_ge_ns=[sum(min(v) <= -t for v in service) for t in TIME_NS],
                cpu_loss_ge_permille=metrics['busy']['loss']['ge_permille'],
                cpu_gain_ge_permille=metrics['busy']['gain']['ge_permille'],
                metrics=metrics), rows


def sensitivity(before, after):
    out = signs([label(r) for r in before], [label(r) for r in after])
    out['metrics'] = {}
    for j, name in enumerate(FIELDS):
        old = [r[j] for r in before]
        new = [r[j] for r in after]
        detail = signs([label([x]) for x in old], [label([x]) for x in new])
        detail['abs_shift_ns'] = distribution([(i, abs(b-a))
            for i, (a, b) in enumerate(zip(old, new, strict=True), 1)])
        out['metrics'][name] = detail
    return out


def reduce(before, after):
    """Take the same 364 rows per revision as f6_ablation, preserving paired IDs."""
    require(len(before) == len(after) == 364, 'paired simultaneous blocks only')
    for revision, batch in [('before', before), ('after', after)]:
        require(digest(pack(batch)) == PINS[revision], 'matrix or order drift '+revision)
    out = dict(schema='eth06-sim-tails90-v1', input_sha256=PINS,
               paired=364, distinct=dict(before=336, after=364), fit_allowed=False,
               id='1-based as in freeze-89-v1/before.csv and after.csv',
               sign='candidate minus control. Any positive coordinate means loss for the case.',
               distributions='Absolute magnitudes by sign, pct per control. Median midpoint, nearest rank p95, null if empty.',
               sensitivity='Absolute change of signed paired deltas in ns over all cases, reversals exclude ties.',
               ge_ns=TIME_NS, ge_permille=CPU_PERMILLE,
               screens='Inclusive sensitivity only. Service excludes busy and end. Gain and loss can overlap.',
               contrasts={})
    for candidate, no_rearm in MASKS.items():
        out['contrasts'][candidate] = {}
        for control in (OFF, '100/100', no_rearm, ON, *[m for m in MASKS if m != candidate]):
            previous, x = compare(before, candidate, control)
            current, y = compare(after, candidate, control)
            out['contrasts'][candidate][control] = dict(before=previous, after=current,
                                                       sensitivity=sensitivity(x, y))
    return out
