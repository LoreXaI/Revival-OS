# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the offline ETH-06 F6 study, or replay without consuming a split."""
import argparse
import json
from pathlib import Path

from . import f6_ack, f6_cache, f6_cross, f6_history, f6_napi, f6_rearm, f6_service
from .f5_84.freeze import pack
from .sustained import require
from .t0_85.reduce85 import read

ROOT = f6_service.ROOT
VERSION = 'f6-86-v1'


def bounds(row):
    """Accounting envelope only, conditional on nested intervals, 100 Hz, 1 core.

    One tick can straddle each endpoint. Charge neither/both boundary ticks to
    the body. Kernel tick sampling is not a continuous CPU-time measurement.
    """
    full = row['spans']['outer_cpu_ticks']
    count = row['metrics']['busy_ms_mib'] * 32 / 10
    duration = row['spans']['interval_h3_ns']
    require(count.is_integer() and 0 <= count <= full and
            0 < duration <= full*10_000_000, 'CPU scope')
    inside = duration//10_000_000
    floor = max(0, int(count) - (full - max(0, inside - 1)))
    ceiling = min(inside+2, int(count))
    return dict(low=floor*10/32, high=ceiling*10/32)


def audit():
    # A retrospective diagnostic only. This branch does not run a sweep or
    # feed any candidate, sorting rule, coefficient, or threshold.
    name = 't0-85-v1/observed.json'
    pin = f6_ack.PINS[name]
    rows = json.loads(read(ROOT/name,pin))['windows']
    span = {r['index']:bounds(r) for r in rows if r['status']=='complete'}
    comparisons = []
    for on,off in [(2,1),(2,3),(11,10),(11,12)]:
        comparisons.append(dict(on=on,off=off,low=span[on]['low']-span[off]['high'],
                                high=span[on]['high']-span[off]['low']))
    return dict(source_sha256=pin, fit_allowed=False, post_hoc=True,
                unit='busy ticks at 100 Hz converted to ms/MiB over 32 MiB',
                scope='Nested body, whole ticks, up to two edge ticks. Not driver cost or confidence intervals.',
                by_window={str(k):v for k,v in span.items()}, on_minus_off=comparisons,
                completions=[dict(window=r['index'],attempts=r['bank']['totals']['complete'],
                                  denied=r['bank']['totals']['denied'])
                             for r in rows if 'bank' in r])


def results():
    return {'cache': f6_cache.run(), 'napi': f6_napi.run(), 'rearm': f6_rearm.run(), 'services': f6_service.run(),
            'cross': f6_cross.run(), 'history': f6_history.run(),
            'ack': f6_ack.run(), 'audit': audit()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,help='create a new folder instead of verifying the published replay')
    out = parser.parse_args().out
    data = results()
    if out:
        out.mkdir(exist_ok=False)
    for name,value in data.items():
        raw = pack(value)
        if out:
            (out/(name+'.json')).write_bytes(raw)
        else:
            require((ROOT/VERSION/(name+'.json')).read_bytes()==raw, 'replay mismatch '+name)
        print(name,len(raw))


if __name__ == '__main__':
    main()
