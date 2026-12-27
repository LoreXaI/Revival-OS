# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic counts and native readings for an interrupted R4 cost block.

Input is the public projection after verification of custody, admission and
generation history. This does not relax the complete-block pricing contract.
"""
import json
from pathlib import Path
import sys

from .f6_cost94 import LAYOUT, cost, require


def reduce_partial(block):
    require(block['phase'] in ('fixture', 'characterization') and
            block['scenario'] == 'GE0-TX-GE1-RX-16MiB-2MiBps' and
            block['fit_allowed'] is False, 'source')
    indices = block['indices']
    require(len(indices) == len(set(indices)) == 2 and
            all(type(n) is int and n > 0 for n in indices), 'interface pair')
    layout = [(p, m) for p, modes in LAYOUT.items() for m in modes]
    require(len(block['windows']) == len(layout), 'explicit missing windows required')
    hashes, rows, missing = set(), [], []
    generation = 0
    for pos, ((profile, mode), case) in enumerate(zip(layout, block['windows']), 1):
        require((case['position'], case['profile'], case['mode']) == (pos, profile, mode)
                and type(case['position']) is type(case['mode']) is int, 'layout')
        if mode:
            generation += 1
        if case['status'] == 'excluded':
            require(not case['pages'] and case['generation_consumed'] is bool(mode)
                    and isinstance(case['reason'], str) and case['reason'], 'unverified gap')
            missing.append(dict(position=pos, mode=mode, reason=case['reason']))
            continue
        require(case['status'] == 'complete' and len(case['pages']) == (2 if mode else 0),
                'admission')
        for port, page in enumerate(case['pages']):
            pin = page['sha256']
            require(pin not in hashes, 'reused page')
            hashes.add(pin)
            direction = ('tx', 'rx')[port]
            obs = cost.observation(page['text'].encode('ascii'), pin=pin, phase=block['phase'],
                boot=block['boot'], port=port, index=indices[port], profiles=profile.split('/'),
                generation=generation, mode=mode, direction=direction, scenario=block['scenario'],
                concurrent=True, block=block['id'], orion_hz=None)
            a = obs['raw_counts']
            require(a['valid'] > 0 and not a['rejected'], 'coverage')
            bins = {}
            for key, counter in a['timing'].items():
                n = counter['count']
                if not n:
                    continue
                bins[key] = dict(count=n, mean=counter['total']/n,
                                 low=counter['low'], high=counter['high'], errors=counter['errors'])
                if key in ('plain', 'special'):
                    bins[key]['operations'] = obs['bins'][key]['operations']
            rows.append(dict(position=pos, profile=profile, mode=mode, port=port, generation=generation,
                             direction=direction, unit=a['unit'], bins=bins, faults=obs['faults'],
                             raw_counts=a, page_sha256=pin))
    require(missing, 'use complete-block reducer')
    return dict(schema='eth06-cost94-partial-v1', phase=block['phase'], block=block['id'],
                missing=missing, rows=rows, fit_allowed=False, promotion=False,
                paired_ns=None, regression=None, nominal_clock_conversion=False)


if __name__ == '__main__':
    print(json.dumps(reduce_partial(json.loads(Path(sys.argv[1]).read_bytes())),
                     allow_nan=False, sort_keys=True, indent=2))
