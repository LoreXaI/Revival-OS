# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay public extracts without opening a network connection."""
import csv
import hashlib
import json
from pathlib import Path
import sys
from . import measure, require, NS
from .continuity import contrast


def validate(folder):
    def load(name):
        return json.loads((folder/name).read_bytes())

    for line in (folder/'SHA256SUMS.txt').read_text().splitlines():
        sig, name = line.split('  ')
        require(Path(name).name == name and
                hashlib.sha256((folder/name).read_bytes()).hexdigest() == sig, 'hash')
    with (folder.parent/'operational-v1/objectives.tsv').open() as f:
        ids = [row['id'] for row in csv.DictReader(f, delimiter='\t')
               if not row['id'].startswith('F6.')]
    require(len(ids) == 35 and ids == list(load('review.json')['ids']), 'scope')
    for s in load('long.json').values():
        v, rows, step = s['measure'], s['pauses_B_ns'], s['stride_B']
        require(v['complete'] and v['received_B'] == 4097 << 20, 'size')
        require(v['count_ge_500ms'] == len(rows) and
                all(n >= NS//2 for _, n in rows), 'pauses')
        offsets = [x for x, _ in rows]
        require(offsets == sorted(set(offsets)), 'ordering')
        match = offsets == list(range(0, v['received_B']-step+1, step))
        require(match == s['regular_including_start'], 'grid')
        for c in v['crossings']:
            require(c['before_B'] <= c['edge_B'] < c['after_B'], 'edge')
            if c['gap_ns'] >= NS//2:
                require([c['before_B'], c['gap_ns']] in rows, 'edge pause')
    for name, run in load('dlna.json').items():
        for trial in run.values():
            rows, marks = trial['rows'], trial['marks']
            require(measure(rows, 9963103) == trial['measure'], 'stream')
            if marks:
                a, b = marks['dispatch'], marks['done']
                inside = [y-x for x, y, _ in rows if x >= a and y <= b]
                require(inside == trial['inside_ns'], 'overlap')
                if b < rows[-1][1]:
                    ref = 1048576 if name == 'media4' else None
                    stats = measure(rows, 9963103, phase=[a, b], reference_Bps=ref)
                    require(stats == trial['concurrent'], 'phase')
    for trial in load('ports.json'):
        cases = trial['cases']
        require(len(cases) == 30 and sum(len(r['directions']) for r in cases) == 54, 'matrix')
        for r in cases:
            times = r['receiver_first_last_gap_ns']
            if len(times) == 2:
                overlap = min(x[1] for x in times)-max(x[0] for x in times)
                require(overlap > 0 and overlap == r['simultaneous_ns'], 'overlap')
    result = load('contrast.json')
    require(contrast(Path(__file__).resolve().parents[3]/'examples/k5') == result['k5'], 'K5')
    tx = load('../f5-score-v1/result.json')
    rx = load('../rx-score-v1/score.json')
    require([dict((k, v['absolute_pct']) for k, v in r['errors_per_MiB'].items())
             for r in tx['rows']] == result['tx_errors_pct'], 'TX')
    require(rx['informative'] == result['rx_informative'] and
            rx['timing_eligible'] == result['rx_timing'], 'RX')


if __name__ == '__main__':
    validate(Path(sys.argv[1]))
    print('ETH-06 pre-f6-v1 OK')
