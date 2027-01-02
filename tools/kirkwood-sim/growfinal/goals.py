# SPDX-License-Identifier: GPL-3.0-or-later
"""GROW-FINAL-02. Stratify archived ALIGN conditions, preserving the client and world."""
from itertools import product
import json

import numpy as np

from align01.challenge import scale
from align01.engine import Engine
from align01.paired import plan
from align01.search import ACTIONS, design, env, envelope, rounded, run
from read04.first import require
from .model import load

MODES = ('G512', 'W256', 'E256', 'E384')
CLIENTS = tuple(product((2, 4), (2, 4)))
EPS = .01
PERCENTILES = [0, 10, 50, 90, 100]


def dist(values):
    return rounded(np.percentile(values, PERCENTILES))


def signed(delta):
    return dict(delta=dist(delta), below=int(np.sum(delta < -EPS)),
                above=int(np.sum(delta > EPS)), mean=round(float(np.mean(delta)), 4))


def spread(rates):
    """Rows are alternative client configurations, columns are matched worlds."""
    lo, hi = rates.min(axis=0), rates.max(axis=0)
    return dict(low=lo, high=hi, gap=hi-lo, gap_pct=100*(hi-lo)/hi,
                sigma=rates.std(axis=0))


def comparison(base, rates, cfg):
    b, r = spread(base), spread(rates)
    delta = rates-base
    # Compare exactly the same reference clients even when ranks change.
    # Among ties give the full range instead of breaking them by row order.
    fixed = {}
    for key in ('low', 'high'):
        mask = base == b[key]
        fixed[key] = dict(min=signed(np.where(mask, delta, np.inf).min(axis=0)),
                          max=signed(np.where(mask, delta, -np.inf).max(axis=0)))
    i, j = np.unravel_index(np.argmin(delta), delta.shape)
    return dict(levels={k: dist(x) for k, x in r.items()},
                reselected={k: signed(r[k]-b[k]) for k in ('low', 'high', 'gap')},
                fixed=fixed, pointwise=signed(delta), worst_world=int(j),
                worst_client=cfg[i], worst_MiBs=rounded([base[i, j], rates[i, j]]),
                narrowed_without_loss=int(np.sum((r['gap'] < b['gap']-EPS) &
                                                 (delta.min(axis=0) >= -EPS))))


def stop_rows(archive):
    ends = np.arange(16*1024, 64*1024+1, 64)
    rows = {}
    for name, mode in zip(MODES, ('B', 'W', '256', '384'), strict=True):
        seq = list(plan(0, 4096, 0, False, 65*1024, None, mode=mode))
        markers, _, widths = np.array(seq).T
        sent = np.r_[0, np.cumsum(widths)]
        jobs = np.searchsorted(markers, ends, side='left')
        unused = sent[jobs]-ends
        if name == 'G512':
            baseline = unused
        delta = unused-baseline
        archived = archive['stops'][mode]
        require(round(float(np.mean(unused)), 4) == archived['mean_KiB']
                and max(unused) == archived['max_KiB'], 'unconsumed')
        rows[name] = dict(n=len(ends), unused_KiB=dist(unused), jobs=dist(jobs),
                          delta_KiB=dist(delta), mean_delta_KiB=round(float(delta.mean()), 4),
                          more=int(sum(delta>0)), equal=int(sum(delta==0)),
                          worst_at_KiB=int(ends[np.argmax(delta)]))
    return rows


def early_stops():
    # Conditional on the first *eligible* marker. No credit under NATIVE,
    # a further 4096 pages for credit-based modes. No EOF near this prefix.
    ends = np.arange(4, 16384+1, 4)
    keys = [64, 128, 132, 192, 256, 260, 384, 512, 640, 1024, 2048, 4096,
            8192, 16384, 16576, 16640, 16768, 17408, 270336]
    grid = np.r_[ends, keys]
    rows = {}
    for page in (32, 64, 96, 128):
        modes = {}
        for name, credit, residual in [('G512', 4096, 128), ('E256', 4096, 256),
                                       ('NATIVE-G512', 0, 128), ('NATIVE-E256', 0, 256)]:
            first = (page + credit) * 4
            # Initial 128 KiB and a native half-window primer. Each below-
            # threshold 128 KiB marker issues the next 128 KiB.
            markers = np.r_[0, 64, np.arange(128, first, 128), first,
                            np.arange(first+128+512-residual, max(keys), 512)]
            widths = np.where(markers < first, 128, 512)
            jobs = np.searchsorted(markers, grid, side='left')
            sent = np.r_[0, np.cumsum(widths)][jobs]
            require((sent >= grid).all(), 'complete prefix')
            extra = (sent-grid)[:len(ends)]
            if name == 'G512':
                ref = extra
            modes[name] = dict(trigger_KiB=first, delta_KiB=dist(extra-ref),
                               unused_KiB=dist(extra), mean_delta_KiB=round(float((extra-ref).mean()),4),
                               more=int(np.sum(extra > ref)), equal=int(np.sum(extra == ref)),
                               at_stop=[[int(x), int(j), int(y-x)] for x,j,y in zip(
                                   keys, jobs[-len(keys):], sent[-len(keys):], strict=True)])
        rows[str(page)] = modes
    return dict(stop_columns=['end_KiB', 'jobs', 'unused_KiB'], n=len(ends), phases_pages=rows)


def goals():
    pins = {}
    grid = load('align-01', 'grid', pins)['final']
    stops = stop_rows(load('align-01', 'paired', pins))
    worlds = env(2603869, 4096)
    engine, scales = Engine(), scale()
    cfg = [f'{rpc*64}.{depth}.2' for rpc, depth in CLIENTS]
    # Four models and four client geometries only, keeping NFSD at two workers.
    vals = np.stack([run(engine, [ACTIONS[m] for m in MODES],
                         [design(scales, rpc, depth, 2, **w) for w in worlds])
                     for rpc, depth in CLIENTS], axis=2)
    rates = vals[0]
    profiles = {}
    for j, client in enumerate(cfg):
        old = [grid['rows'][grid['labels'].index(f'{k}.{client}')][:-1] for k in MODES]
        require(rounded(envelope(vals[:, :, j])) == old, 'ALIGN envelopes')
        profiles[client] = {m: dict(rate=dist(rates[i, j]),
                                   paired=signed(rates[i, j]-rates[0, j]),
                                   cpu_delta_ms_MiB=dist(vals[3, i, j]-vals[3, 0, j]),
                                   jobs=dist(vals[5, i, j]),
                                   exposure_delta_KiB=dist(vals[4, i, j]-vals[4, 0, j]),
                                   gap99_delta_ms=dist(vals[1, i, j]-vals[1, 0, j]))
                            for i, m in enumerate(MODES)}
    groups = {}
    index = np.arange(len(worlds))
    for group, ids in {'first': index[:2048], 'last': index[2048:], 'all': index}.items():
        group_rates = rates[:, :, ids]
        groups[group] = {m: comparison(group_rates[0], row, cfg)
                         for m, row in zip(MODES, group_rates, strict=True)}
        for metrics in groups[group].values():
            metrics['worst_world'] = int(ids[metrics['worst_world']])
    return dict(seed=2603869, n=len(worlds), order=MODES, clients=cfg,
                matched=groups, profiles=profiles, percentiles=PERCENTILES, eps_MiBs=EPS,
                stops=stops, native=early_stops(), pins=pins,
                losses={m: dict(n=int(mask.sum()),
                                more_jobs=int((mask & (vals[5, i]>vals[5, 0])).sum()),
                                more_cpu=int((mask & (vals[3, i]>vals[3, 0])).sum()),
                                worst_extra_cpu=round(float((vals[3, i]-vals[3, 0]).max()), 5))
                        for i, m in enumerate(MODES) for mask in [rates[i]<rates[0]-EPS]},
                witnesses={m: worlds[row['worst_world']] for m, row in groups['all'].items()})


if __name__ == '__main__':
    print(json.dumps(goals(), sort_keys=True, indent=1, allow_nan=False))
