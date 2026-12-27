# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only contrasts of the sealed R4 cache block. No load or implicit fit.

The custodian must verify admission, cold validation seal, port and boot
identities, lease, coverage, exposure and chain of page digests separately.
This module checks the projections, not the physical custody of the NAS.
"""
import json
from pathlib import Path
import sys

from . import f6_cost92 as cost
from .sustained import require


# Numbering from the frozen 94 sequence. Mode zero has no page.
PROFILES = ('001/010', '001/000', '000/010', '000/000')
LAYOUT = {
    p: (0, 1, 0, 1, 4, 1, 5, 1, 6, 1, 2, 1, 3, 1) if i == 0 else (1, 4, 1, 2, 1)
    for i, p in enumerate(PROFILES)
}


def read_pages(block):
    """Retain the complete direction of interest even for unusable timing."""
    require(block['phase'] in ('fixture', 'characterization') and
            block['scenario'] == 'GE0-TX-GE1-RX-16MiB-2MiBps' and
            block['fit_allowed'] is False, 'wrong block')
    indices = block['indices']
    require(len(indices) == len(set(indices)) == 2 and
            all(type(n) is int and n > 0 for n in indices), 'interface pair')
    # A missing independent clock witness invalidates only native tick pricing.
    rate = block['orion_hz']
    require(rate is None or (type(rate) is int and rate in (200000000, 166666667)), 'clock')
    generation = 0
    positions = {}
    groups = {}
    for profile, modes in LAYOUT.items():
        for mode in modes:
            positions[len(positions) + 1] = (profile, mode)
    require(len(block['windows']) == len(positions), 'incomplete cost block')
    seen = set()
    order = {p: [] for p in PROFILES}
    hashes = set()
    pages = []
    for case in block['windows']:
        pos = case['position']
        require(type(pos) is int and pos in positions and pos not in seen and
                case['status'] == 'complete', 'incomplete or repeated window')
        seen.add(pos)
        profile, mode = positions[pos]
        require(case['profile'] == profile and type(case['mode']) is int and
                case['mode'] == mode, 'window identity')
        order[profile].append(pos)
        require(len(case['pages']) == (2 if mode else 0), 'unexpected page count')
        if not mode:
            continue
        generation += 1
        for port, page in enumerate(case['pages']):
            pin = page['sha256']
            require(pin not in hashes, 'reused page')
            hashes.add(pin)
            data = cost.observation(page['text'].encode('ascii'), pin=pin,
                phase=block['phase'], boot=block['boot'], port=port, index=indices[port],
                profiles=profile.split('/'), generation=generation, mode=mode,
                direction=('tx', 'rx')[port], scenario=block['scenario'], concurrent=True,
                block=block['id'], orion_hz=rate)
            require(data['raw_counts']['valid'] > 0, 'unobserved direction')
            data['position'] = pos
            pages.append(data)
            if mode != 1:
                groups[profile, port, mode] = data
    require(all(seq == sorted(seq) for seq in order.values()), 'shared control order')
    return pages, groups


def contrasts(block):
    pages, groups = read_pages(block)
    clocks, sensitivity, pairs = [], [], []
    for (profile, port, mode), row in groups.items():
        label = dict(profile=profile, port=port, mode=mode, position=row['position'])
        if mode >= 4:
            clocks.append(dict(**label, control=cost.controls([row]) if row['usable'] else None))
        else:
            ref = groups[profile, port, 4]
            adjusted = None
            if row['usable'] and ref['usable']:
                adjusted = cost.subtract(row, [ref])
            sensitivity.append(dict(**label, empty_position=ref['position'], adjusted=adjusted))
    # Compare one selector while holding the peer fixed. No pooling opposite directions.
    for port, changes in enumerate((((3, 1), (2, 0)), ((3, 2), (1, 0)))):
        for left, right in changes:
            stock, variant = PROFILES[left], PROFILES[right]
            x, y = [groups[p, port, 2] for p in (stock, variant)]
            u, v = [groups[p, port, 4] for p in (stock, variant)]
            refs = dict(stock_refs=[u], variant_refs=[v]) if u['usable'] and v['usable'] else {}
            for kind in ('plain', 'special'):
                if x['usable'] and y['usable']:
                    delta = cost.paired(x, y, kind, **refs)
                else:
                    delta = dict(available=False, reason='ineligible timing')
                pairs.append(dict(port=port, kind=kind, profiles=[stock, variant],
                                  positions=[x['position'], y['position']], contrast=delta))
    return dict(schema='eth06-cost94-v1', phase=block['phase'], block=block['id'],
                fit_allowed=False, promotion=False, timings=pages, clocks=clocks,
                sensitivity=sensitivity, pairs=pairs, regression=None,
                limit='One native control and one timed-turn page per port and profile. '
                      'No between-window timer dispersion or identifiable within-profile slope.')


if __name__ == '__main__':
    print(json.dumps(contrasts(json.loads(Path(sys.argv[1]).read_bytes())),
                     allow_nan=False, sort_keys=True, indent=2))
