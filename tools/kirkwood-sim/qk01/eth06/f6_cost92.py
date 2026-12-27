# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline contrasts of sealed cache91 pages. No capture, validation reuse or model update."""
from hashlib import sha256
from statistics import median
from math import fsum
import re

from .f6_driver.cache91.decode91 import decode
from .sustained import require


def observation(raw, *, pin, phase, boot, port, index, profiles, generation, mode,
                direction, scenario, concurrent, block, orion_hz):
    """Call after independent admission. Keep raw bytes under their original seal."""
    require(phase in ('fixture', 'characterization') and sha256(raw).hexdigest() == pin,
            'phase or page pin')
    require(port in (0, 1) and direction in ('rx', 'tx') and type(concurrent) is bool
            and all(type(x) is str and x for x in (scenario, block, boot))
            and len(profiles) == 2 and all(re.fullmatch('[01]{3}', s) for s in profiles),
            'stratum')
    profile = int(profiles[port], 2)
    page = decode(raw, index, profile, generation, mode)
    arm = page[direction]
    ticks = mode <= 4
    clock_ok = page['rate_consistent'] and page['mac_hz'] == orion_hz
    faults = [key for key in ('rejected', 'failed', 'miss', 'emergency', 'tx_error', 'tx_missing')
              if arm[key]]
    usable = arm['timing_usable'] and (clock_ok or not ticks) and not faults
    factor = 1e9/orion_hz if ticks and clock_ok else 1
    bins = {}
    for j,key in enumerate(('plain','special')):
        require(arm['timing'][key]['count'] or not any(arm['sampled_work'][j]), 'orphan work')
    for kind, counter in arm['timing'].items():
        n = counter['count']
        if not n:
            continue
        row = dict(n=n, total_ns=counter['total']*factor if usable else None)
        if kind in ('plain', 'special'):
            work = arm['sampled_work'][int(kind == 'special')]
            # Stock need not get/put a cached head. Compare data requests or consumed skbs.
            row.update(work=work, operations=work[2 if direction == 'rx' else 3])
        bins[kind] = row
    return dict(phase=phase, boot=boot, port=port, index=index,
                profile=profile, peer=int(profiles[1-port], 2), generation=generation,
                direction=direction, scenario=scenario, concurrent=concurrent, block=block,
                mode=mode, rate=orion_hz, clock_ok=clock_ok, usable=usable, faults=faults,
                page_sha256=pin, raw_counts=arm, bins=bins, fit_allowed=False)


def _same(rows, *, match_profile=True, match_block=True):
    keys = ['phase', 'boot', 'port', 'index', 'peer', 'direction', 'scenario', 'concurrent', 'rate']
    if match_profile:
        keys.append('profile')
    if match_block:
        keys.append('block')
    require(rows and all(r['usable'] for r in rows), 'missing or ineligible timing')
    require(len({tuple(r[k] for k in keys) for r in rows}) == 1, 'mixed strata')
    for key in ('generation', 'page_sha256'):
        require(len({r[key] for r in rows}) == len(rows), 'reused page')


def controls(rows):
    """Separate adjacent-read spacings, including spread within and across windows."""
    _same(rows, match_block=False)
    mode = rows[0]['mode']
    require(mode in (4, 5, 6) and all(r['mode'] == mode for r in rows), 'mixed clock')
    readings = [r['bins']['pair'] for r in rows]
    means = [b['total_ns']/b['n'] for b in readings]
    extrema = [r['raw_counts']['timing']['pair'] for r in rows]
    scale = 1e9/rows[0]['rate'] if mode == 4 else 1
    return dict(mode=mode, windows=len(rows), readings=sum(x['n'] for x in readings),
                zeros=sum(x['zeros'] for x in extrema), window_means_ns=means,
                median_ns=median(means), spread_ns=max(means)-min(means) if len(rows)>1 else None,
                low_ns=min(x['low'] for x in extrema)*scale,
                high_ns=max(x['high'] for x in extrema)*scale)


def subtract(row, refs):
    """Sensitivity to the same timer only, once per measured interval, never per skb."""
    _same([row, *refs], match_block=False)
    require(row['mode'] in (2, 3) and refs and all(r['mode'] == 4 for r in refs), 'native only')
    control = controls(refs)
    results = {}
    for name, b in row['bins'].items():
        raw = b['total_ns']/b['n']
        results[name] = dict(raw_ns=raw, adjusted_ns=raw-control['median_ns'],
                             range_ns=[raw-max(control['window_means_ns']),
                                       raw-min(control['window_means_ns'])])
    return dict(control=control, intervals=results, transfer_proven=False)


def paired(stock, variant, kind='plain', *, stock_refs=(), variant_refs=()):
    """Strict per-block contrast. Positive means fewer ns with the variant."""
    _same([stock, variant], match_profile=False)
    bit = 2 if stock['direction'] == 'rx' else 1
    require(stock['mode'] == variant['mode'] == 2 and kind in ('plain', 'special')
            and not stock['profile'] & bit and variant['profile'] == stock['profile'] | bit,
            'one selector')
    if kind not in stock['bins'] or kind not in variant['bins']:
        return dict(available=False, reason='absent bin')
    a, b = stock['bins'][kind], variant['bins'][kind]
    ops = a['operations']
    if not ops or ops != b['operations'] or a['n'] != b['n']:
        return dict(available=False, reason='unequal or empty exposure')
    gain = (a['total_ns']-b['total_ns'])/ops
    result = dict(available=True, kind=kind, operations=ops, turns=a['n'],
                  saving_ns_per_op=gain, variant_delta_ns_per_op=-gain,
                  work=[a['work'], b['work']], adjusted_range_ns_per_op=None,
                  mixed_events=kind == 'special', fit_allowed=False)
    if stock_refs and variant_refs:
        _same([stock, variant, *stock_refs, *variant_refs], match_profile=False, match_block=False)
        x, y = [subtract(r, c)['intervals'][kind]['range_ns']
                for r, c in ((stock,stock_refs), (variant,variant_refs))]
        result['adjusted_range_ns_per_op'] = [(x[0]-y[1])*a['n']/ops, (x[1]-y[0])*a['n']/ops]
    return result


def _line(points):
    # Equal weight per archived window, never treat every sampled poll as an independent row.
    x = fsum(a for a, _ in points)/len(points)
    y = fsum(b for _, b in points)/len(points)
    xx = fsum((a-x)**2 for a, _ in points)
    if not xx:
        return None
    slope = fsum((a-x)*(b-y) for a,b in points)/xx
    intercept = y-slope*x
    return dict(intercept_ns_per_turn=intercept, marginal_ns_per_op=slope,
                max_residual_ns=max(abs(b-intercept-slope*a) for a,b in points))


def regression(rows, kind='plain', refs=()):
    """T/n = alpha + beta * operations/n over comparable windows; descriptive only."""
    _same([*rows, *refs], match_block=False)
    require(rows and kind in ('plain','special') and all(r['mode']==2 for r in rows),
            'turns only')
    require(len({r['block'] for r in rows}) == len(rows), 'duplicate block')
    bins = [r['bins'][kind] for r in rows if kind in r['bins']]
    points = [(b['operations']/b['n'], b['total_ns']/b['n']) for b in bins]
    result = dict(kind=kind, points=points, missing=len(rows)-len(points), line=None,
                  mixed_events=kind=='special', fit_allowed=False)
    if refs:
        require(all(r['mode']==4 for r in refs), 'native only')
        result['control'] = controls(refs)
    if len(points)<3 or len({x for x,_ in points})<2:
        return result
    line = result['line'] = _line(points)
    loo = [_line(points[:i]+points[i+1:]) for i in range(len(points))]
    if all(loo):
        slopes = [p['marginal_ns_per_op'] for p in loo]
        line['omit_one_range_ns_per_op'] = [min(slopes), max(slopes)]
    if refs:
        line['intercept_minus_empty_ns'] = line['intercept_ns_per_turn']-result['control']['median_ns']
        # Only subtract a block-specific reference when all retained blocks have one.
        # Removing the same constant everywhere can only shift the intercept.
        by_block = {}
        for ref in refs:
            pair = ref['bins']['pair']
            by_block.setdefault(ref['block'], []).append(pair['total_ns']/pair['n'])
        retained = [r['block'] for r in rows if kind in r['bins']]
        if all(block in by_block for block in retained):
            adjusted = [(x,y-median(by_block[k])) for (x,y),k in zip(points,retained)]
            result['block_adjusted'] = _line(adjusted)
            result['block_adjusted']['marginal_change_ns_per_op'] = (
                result['block_adjusted']['marginal_ns_per_op'] - line['marginal_ns_per_op'])
    return result
