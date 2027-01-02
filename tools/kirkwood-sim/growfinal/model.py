# SPDX-License-Identifier: GPL-3.0-or-later
"""GROW-FINAL-01. Four fixed variants, no tuning, no inference of reset frequency."""
import json
from itertools import product
from statistics import median

import numpy as np

from align01.admission.capture import EVIDENCE
from align01.challenge import scale
from align01.engine import Engine, IX, OX
from align01.mixed import COLUMNS
from align01.paired import cuts
from align01.search import ACTIONS, design, env, rounded, run
from pipeline01.concurrency import run as concurrent
from read04.first import require, sha
from .variants import MODES


def load(topic, name, pins):
    folder = EVIDENCE / topic / 'v1'
    filename = name + '.json'
    raw = (folder / filename).read_bytes()
    pin = sha(raw)
    require(f'{pin}  {filename}' in (folder / 'SHA256SUMS.txt').read_text().splitlines(), filename)
    pins[f'{topic}/v1/{filename}'] = pin
    return json.loads(raw)


def align(engine, scales, pins):
    """Check only the original two actions and RPC 128 / depth 2 / workers 2."""
    grid = load('align-01', 'grid', pins)['final']
    robust = load('align-01', 'robust', pins)
    clock = load('align-01', 'challenge', pins)['clock']['rows']
    cfg = [design(scales, 2, 2, 2, **w) for w in env(2603869, 4096)]
    vals = run(engine, [ACTIONS['G512'], ACTIONS['E256']], cfg)
    delta = vals[0, 1] - vals[0, 0]
    effect = grid['local_delta']['E256.128.2.2']
    require(rounded([min(delta), np.percentile(delta, 10), median(delta), max(delta),
                     np.mean(delta < -.01), np.mean(delta > .01)]) == effect[:6], 'paired')
    require(np.array_equal(vals[3, 0], vals[3, 1]) and
            np.array_equal(vals[5, 0], vals[5, 1]), 'CPU / jobs')
    robust_rows = {group: dict(zip(robust['columns'],
                   r['rows'][robust['labels'].index('512/256')], strict=True))
                   for group, r in robust['data'].items()}
    require(len(robust_rows) == 4 and all(r['min'] == 0 for r in robust_rows.values()), 'floor')
    keys = ['G512.128.2.2', 'E256.128.2.2', 'G512.256.2.2', 'E256.256.2.2']
    return dict(n=len(delta), losses_gt_001=int(sum(delta < -.01)),
                gains_gt_001=int(sum(delta > .01)),
                delta_128_MiBs=rounded(np.percentile(delta, [0, 10, 50, 90, 100])),
                median_jobs=float(np.median(vals[5, 1])),
                baseline={k: dict(zip(grid['columns'], grid['rows'][grid['labels'].index(k)],
                                      strict=True)) for k in keys},
                robust=robust_rows,
                historical_clocks_phase_zero={k: {v: r[v+'.0'] for v in ('G512', 'E256')}
                                              for k, r in clock.items()})


def onsets(pins):
    """ALIGN-01B events are 4 KiB pages. Include the 32 pages before the first wide I/O."""
    controlled = load('align-01b', 'capture', pins)['ordered']
    starts = {'reference': [262, 262]}
    for name, case in [('ordered', 0), ('swap', 1), ('two_swaps', 5)]:
        starts[name] = []
        for m in ['ref', 'pG']:
            row = controlled[m]['rows'][case+2]
            require(row['rpc'] == 160 and row['case'] == case, 'controlled')
            if row['grants']:
                trigger = row['grants'][0]
            else:
                _, first, last = row['steps'][-1]
                require(first[0] == 'C' and first[-1] == 0 and
                        last[3]-first[3] == last[-1], 'unbroken final run')
                trigger = first[3] + 4096
            require(trigger % 16 == 0, 'cell')
            starts[name].append((trigger + 32)//16)
    return starts


def single(engine, scales, starts):
    # Reuse the two-stage CPU envelope from ALIGN. Prefix with the identical
    # per-byte service to compare steady rates on the last 232 MiB.
    configs = list(product(starts, (2, 4), (1, 2), (50, 350)))
    inputs = [design(scales, rpc, depth, 2, 0, 16, 200, first=onset, setup=setup)
              for case, rpc, depth, setup in configs for onset in starts[case]]
    def record(z):
        record.z = z
        return engine(z)
    values = run(record, [ACTIONS['G512'], ACTIONS['E256']], inputs)
    prefix = record.z.copy()
    prefix[:, IX['size']] = 32*16
    elapsed = engine(prefix)[:, OX['ns']].reshape(2, -1)
    rates = values[0]
    steady = 232e9/(264e9/rates - elapsed)
    columns = 'MiB_s p99_ms max_ms ms_per_MiB exposure_KiB jobs unused_KiB last232_MiB_s'.split()
    data = {}
    for i, (name, rpc, depth, setup) in enumerate(configs):
        v = np.concatenate((values, steady[None, ...]))[:, :, i*2:i*2+2].reshape(-1, 4)
        g, r, e, er = v[0]
        effects = rounded([r-g, e-g, er-g, er-e, er-r, er-e-r+g])
        data[f'{name}-{rpc*64}-{depth}-{setup}'] = dict(effects=effects, rows=rounded(v.T))
    return dict(columns=columns, effect_MiBs='R E ER R_given_E E_given_R interaction'.split(),
                data=data)


def dual(mode, ports, q, delay, short, starts):
    # One perturbed opening. The second always starts ordered. Each reader
    # has its own file, 1 GiB apart. Keep the same READ-04 primer for both.
    first = iter(starts)
    residue = 256 if mode.startswith('E') else 128
    def grants(extra, region, phase, boundary, stop, pressure_at):
        threshold = next(first) * 64
        off = 0
        tail = 128
        while True:
            marker = off if off < 256 else 192 if off == 256 else off-tail
            if marker >= stop:
                break
            size = 512 if off >= threshold else 128
            yield marker, off, size
            off += size
            tail = residue if size == 512 else 128
    trial = concurrent(ports=ports, queue=q, delay_us=delay, schedule=grants,
                       sizes=(264, 1 if short else 264), rate=110 if ports == 1 else 76.5,
                       cpu=(6, 6), bus=512)
    return [trial[k] for k in COLUMNS[:8]]


def second(starts, pins):
    paired = load('align-01', 'paired', pins)
    offsets = load('align-01', 'offsets', pins)
    require(paired['columns'] == COLUMNS, 'dual schema')
    for key in ('B', '256'):
        s = cuts(key)
        require(json.loads(json.dumps(s)) == paired['stops'][key], 'stop sweep')
    regions = {key: {k: v for k, v in rows['256'].items() if k != 'points'}
               for key, rows in offsets['groups'].items()}
    points = {}
    # Revisit the known adverse cases without searching for new offsets.
    for p, q, us, short in ((1, 0, 12000, False), (1, 0, 484000, True),
                            (2, 320, 480000, True), (2, 320, 493000, True),
                            (2, 320, 500000, True), (2, 0, 500000, True)):
        key = f'{p}-{q}-' + ('short' if short else 'skew')
        point = {}
        for case, (base, recovered) in starts.items():
            other = 262 if case == 'reference' else starts['ordered'][0]
            point[case] = [dual(m, p, q, us, short,
                                [recovered if m.endswith('-R') else base, other]) for m in MODES]
        a, _, b, _ = point['reference']
        v = offsets['groups'][key]['256']['points'][offsets['shifts_us'][key.split('-')[-1]].index(us)]
        require([round(100*(b[0]/a[0]-1), 4), round(b[2][1]-a[2][1], 4), sum(b[7]), sum(a[7])] == v,
                'offset check')
        points[f'{key}-{us}'] = point
    return dict(columns=COLUMNS[:8], points=points, offsets=regions,
                cuts={m: paired['stops'][k] for m, k in [('G512', 'B'), ('E256', '256')]})


def report():
    pins = {}
    engine = Engine()
    scales = scale()
    starts = onsets(pins)
    return dict(order=MODES, inputs=pins, first_64KiB=starts,
                original=align(engine, scales, pins),
                factorial=single(engine, scales, starts),
                concurrency=second(starts, pins))


if __name__ == '__main__':
    print(json.dumps(report(), indent=1, sort_keys=True, allow_nan=False))
