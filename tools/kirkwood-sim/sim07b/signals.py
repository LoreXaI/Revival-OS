# SPDX-License-Identifier: GPL-3.0-or-later
"""One-step local progress warning, retrospectively scored on archived NAS clocks."""
import csv
from hashlib import sha256
import json
from statistics import median_low

from qk01.eth06.sustained.review84 import physical
from sim07.network import ROOT, PINS as NETWORK_PINS, _read
from sim07.tcp import PINS as TCP_PINS, data

PINS = {
    'flows83-v1/flows.csv': '8f578f6e5b872e469f9309780e55fe1c07ffdfd1105d8941f4b00c5f98b4f1c9',
    'char-94-v1/flows.json': '811544992a033988d1f7066ab77ab45b4c0c83b4774f850601cdb7895d235e88',
    'turn84-v1/ladder-84.json': TCP_PINS['turn84-v1/ladder-84'],
    'turn84-v1/plateau-84a.json': NETWORK_PINS['turn84-v1/plateau-84a'],
}


def _aggregate(name):
    raw = (ROOT / name).read_bytes()
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(name)
    return raw.decode()


def _coverage():
    flows = list(csv.DictReader(_aggregate('flows83-v1/flows.csv').splitlines()))
    windows = json.loads(_aggregate('char-94-v1/flows.json'))
    ratios = [w['guard_interval_cs'] * 10_000_000 /
              max(f['nas_elapsed_ns'] for f in w['flows']) for w in windows]
    return {
        '83_flow_totals': len(flows),
        '94_windows': len(windows),
        '94_flows': sum(len(w['flows']) for w in windows),
        '94_nas_hz': sorted({f['nas_hz'] for w in windows for f in w['flows']}),
        '94_guard_to_longest_flow_range': [round(fn(ratios), 3) for fn in (min, max)],
    }


def _trials(times, skip=0):
    """Emit (decision time, target end, alert, already slow, future slow).

    Reference lasts 8 MiB from first positive I/O, or from milestone skip.
    At each decision only the following disjoint 4 MiB supply the label.
    """
    if len(times) < skip + 16 or len(times) % 4 or skip not in (0, 8):
        raise ValueError('incomplete series')
    if times[0] < 0 or any(a >= b for a, b in zip(times, times[1:])):
        raise ValueError('milestone clock')
    t = [0, *times]
    ref = t[skip+8] - t[skip]
    for end in range(skip+12, len(times), 4):
        past = 200 * (t[end] - t[end-4])
        yield (t[end], t[end+4], past >= 110 * ref, past >= 125 * ref,
               200 * (t[end+4] - t[end]) >= 125 * ref)


def _score(rows):
    # Persistence is also the no-alert control for the onset-only subset.
    def confusion(index, onset=False):
        result = dict(tp=0, fp=0, fn=0, tn=0)
        for row in rows:
            if onset and row[3]:
                continue
            alarm = row[index] if index is not None else False
            result[('t' if alarm == row[4] else 'f') + ('p' if alarm else 'n')] += 1
        return result

    remaining = [end - start for start, end, alarm, slow, target in rows
                 if alarm and not slow and target]
    horizon = ([f(remaining) for f in (min, median_low, max)] if remaining else None)
    return dict(n=len(rows), onset_hit_target_ns_min_mid_max=horizon, warning=confusion(2), persistence=confusion(3),
                silent=confusion(None), onset=confusion(2, True))


def report():
    counts = _coverage()
    all_rows = []
    shifted = []
    by_flow = {}
    by_profile = {}
    for size, source in ((64, data('turn84-v1/ladder-84')),
                         (256, _read('turn84-v1/plateau-84a'))):
        physical(source, size)
        for flow in source['rows']:
            ident = flow['id']
            kind = 'solo' if '-solo-' in ident else 'dual'
            rate = flow['offer_MiB_s'] or 'free'
            key = f"{size}-{kind}-{flow['role']}-{rate}"
            times = flow['progress']
            trials = list(_trials(times))
            by_flow[ident] = _score(trials)
            by_profile.setdefault(key, []).extend(trials)
            all_rows.extend(trials)
            shifted.extend(_trials(times, skip=8))
    return dict(schema='sim07b-signals-1', fit_allowed=False,
                target='next 4 MiB NAS local I/O time per byte >=125% of first 8 MiB',
                alert='preceding 4 MiB >=110%, persistence >=125%',
                source_sha256=PINS.copy(), coverage=counts,
                per_flow=by_flow, profiles={k: _score(v) for k, v in by_profile.items()},
                descriptive_pool=_score(all_rows), skip_first_8_MiB=_score(shifted))


if __name__ == '__main__':
    print(json.dumps(report(), indent=2, sort_keys=True))
