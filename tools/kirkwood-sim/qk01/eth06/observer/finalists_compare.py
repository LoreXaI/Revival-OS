# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare a published b9 forecast to a separately verified physical receipt.

No fitting or partial batches. Source admission, boot, program identities, guard
receipts and payload digests must also be verified against B's original archive.
The CLI checks the two externally supplied digests before loading either JSON.
"""
import argparse
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
from statistics import mean, median

from .validation import decode, digest, fields, integer
from .verify_combined import read, require

IMAGE = 'b9f89c0c7442ae9b787d5a4923a5e6812a0ef3bd65a8c0fb6f819de4bb6eed2f'
PROFILE = 'sys01-b9-physical-v1'
MIB = 245
N = 6
NATIVE = '7e680214b3b5cce273c1314e0d0f0ef6524791a2b12a40b7f29d85b5be0244b3'
LISTENER = '1a9a4dcee3c79644c1ce8676482a11849913f1dd3f434aac61b4f32ff5cb6300'
TIMES = ('first_get_ms', 'steady_get_ms', 'max_first_gap_ms', 'max_steady_gap_ms',
         'https_first_ms', 'https_next_ms', 'https_mean_ms')
METRICS = TIMES + ('elapsed_ms', 'throughput_mib_s', 'active_mib_s',
                   'worker_ms_per_get', 'worker_cpu_ms_mib', 'global_busy_ms',
                   'cpu_global_ms_per_mib', 'global_tasks', 'available_delta_kib',
                   'worker_rss_after_kib', 'global_window_ms', 'thermal_checks',
                   'worker_first_ms', 'worker_steady_ms_per_get')
PAIRS = (('first_get_ms', 'steady_get_ms'), ('https_first_ms', 'https_next_ms'),
         ('max_first_gap_ms', 'max_steady_gap_ms'))
ADMISSION = ('admitted', 'standby', 'custody', 'digests', 'postflight', 'cleanup',
             'guard', 'identity', 'freshness', 'single_worker', 'no_wake_or_io',
             'mapping', 'https_success', 'native_cgi', 'same_boot', 'single_socket',
             'fixture', 'thermal_protection', 'clock_coverage')


def series(data, n, low=0):
    require(type(data) is list and len(data) == n, 'cardinality')
    for value in data:
        integer(value, low)
    return data


def physical(batch):
    """The public, normalized export uses integer clocks, ticks and KiB."""
    fields(batch, ['schema', 'p1_sha256', 'lot_sha256', 'sessions', 'protocol',
                   'native_sha256', 'listener_sha256'])
    digest(batch['lot_sha256'])
    require(batch['schema'] == PROFILE and batch['p1_sha256'] == IMAGE, 'physical profile')
    require(batch['native_sha256'] == NATIVE and batch['listener_sha256'] == LISTENER,
            'native/isolated mapping')
    protocol = batch['protocol']
    require(protocol == dict(https='/api/telemetry', http='1.1', tls='1.3',
                             due_ms=[150, 15150], storage='standby', fixture='RAM',
                             web='native-c', socket='per-message', read_mib=[8]*6 + [1],
                             internal_kib=120, guard='R3'), 'incompatible protocol')
    rows = batch['sessions']
    require(type(rows) is list and len(rows) == N, 'incomplete lot')
    seen = set()
    result = []
    for i, row in enumerate(rows, 1):
        fields(row, ('index', 'manifest_sha256', 'checks', 'payload_bytes', 'get_ns',
                     'elapsed_ns', 'sink_intervals_ns', 'https_ns', 'https_start_ns',
                     'get_start_ns', 'worker_first_ticks', 'thermal_checks',
                     'worker_ticks', 'global_busy_ticks', 'ticks_per_s', 'global_tasks', 'global_window_ns',
                     'available_kib', 'worker_rss_after_kib'))
        digest(row['manifest_sha256'])
        integer(row['index'], 1)
        require(i == row['index'] and row['manifest_sha256'] not in seen, 'identity/order')
        seen.add(row['manifest_sha256'])
        fields(row['checks'], ADMISSION)
        require(all(v is True for v in row['checks'].values()), 'admission')
        require(series(row['payload_bytes'], 5, 1) == [49 << 20] * 5, 'file sizes')
        get = series(row['get_ns'], 5, 1)
        elapsed = row['elapsed_ns']
        integer(elapsed, sum(get))
        gaps = row['sink_intervals_ns']
        require(type(gaps) is list and len(gaps) == 5, 'sink series')
        for d, g in zip(get, gaps):
            require(0 < sum(series(g, 7)) <= d, 'sink beyond GET')
        https = series(row['https_ns'], 2, 1)
        starts = series(row['get_start_ns'], 5)
        require(starts[0] == 0 and starts[-1] + get[-1] == elapsed and
                all(a+d <= b for a, d, b in zip(starts, get, starts[1:])), 'GET clocks')
        send = series(row['https_start_ns'], 2)
        require(send[0]+https[0] <= send[1], 'simultaneous HTTPS')
        overlap = [[max(0, min(a+h, b+d) - max(a, b)) for b, d in zip(starts, get)]
                   for a, h in zip(send, https)]
        require(integer(row['ticks_per_s']) == 100, 'H3 clock')
        worker = integer(row['worker_ticks'], 1) * 10
        first = row['worker_first_ticks']
        if first is not None:
            first = integer(first, 1, row['worker_ticks']-1) * 10
        busy = window = available = None
        if row['global_window_ns'] is None:
            require(all(row[k] is None for k in ('global_busy_ticks', 'global_tasks',
                                                 'thermal_checks')), 'global scope')
        else:
            lo, hi = series(row['global_window_ns'], 2, 1)
            require(lo <= hi and hi >= elapsed, 'global bracket')
            window = (lo + hi) / 2e6
            if row['global_busy_ticks'] is not None:
                busy = integer(row['global_busy_ticks'], 1) * 10
                require(worker <= busy <= hi / 1e6 + 50, 'global CPU bracket')
        for k in ('global_tasks', 'worker_rss_after_kib', 'thermal_checks'):
            if row[k] is not None:
                integer(row[k])
        if row['available_kib'] is not None:
            before, after = series(row['available_kib'], 2)
            available = after - before
        result.append(dict(
            global_window_ms=window, thermal_checks=row['thermal_checks'],
            worker_first_ms=first,
            worker_steady_ms_per_get=None if first is None else (worker-first)/4,
            https_get=[[i+1 for i, t in enumerate(spans) if t] for spans in overlap],
            overlap_ms=[sum(spans)/1e6 for spans in overlap],
            skew_ms=[t/1e6-plan for t, plan in zip(send, protocol['due_ms'])],
            elapsed_ms=elapsed / 1e6, throughput_mib_s=MIB * 1e9 / elapsed,
            active_mib_s=MIB * 1e9 / sum(get), worker_ms_per_get=worker / 5,
            worker_cpu_ms_mib=worker / MIB, global_busy_ms=busy,
            cpu_global_ms_per_mib=None if busy is None else busy / MIB, global_tasks=row['global_tasks'],
            available_delta_kib=available,
            worker_rss_after_kib=row['worker_rss_after_kib'],
            first_get_ms=get[0] / 1e6, steady_get_ms=mean(get[1:]) / 1e6,
            max_first_gap_ms=max(gaps[0]) / 1e6,
            max_steady_gap_ms=max(map(max, gaps[1:])) / 1e6,
            https_first_ms=https[0] / 1e6, https_next_ms=https[1] / 1e6,
            https_mean_ms=mean(https) / 1e6,
            sink_intervals_ms=[[v / 1e6 for v in g] for g in gaps],
            get_ms=[v / 1e6 for v in get], https_ms=[v / 1e6 for v in https]))
    return result


def error(predicted, actual, sensitivity):
    """Samples are exchangeable. Sort both for a distributional distance only."""
    p, a = mean(predicted), mean(actual)
    lo, hi = min(predicted), max(predicted)
    bounds = [mean(values) for values in sensitivity]
    delta = a - p
    return dict(predicted=p, observed=a, signed=delta, absolute=abs(delta),
                relative_pct=None if p == 0 else 100 * delta / abs(p),
                predicted_median=median(predicted), observed_median=median(actual),
                median_scenario_range=[min(map(median, sensitivity)), max(map(median, sensitivity))],
                median_error=median(actual) - median(predicted),
                central_range=[lo, hi], observed_range=[min(actual), max(actual)],
                central_hits=sum(lo <= x <= hi for x in actual), n=len(actual),
                mean_scenario_range=[min(bounds), max(bounds)],
                mean_in_scenarios=min(bounds) <= a <= max(bounds),
                sorted_mae=mean(abs(x - y) for x, y in
                                zip(sorted(predicted), sorted(actual), strict=True)))


def ordering(a, b):
    # Sign on unrounded means. A tie is never credited as an inversion.
    return 'tie' if a == 0 or b == 0 else 'inverted' if (a < 0) != (b < 0) else 'same'


def contrasts(pred, obs):
    out = {}
    def record(label, x, y):
        out[label] = dict(predicted_ms=x, observed_ms=y, status=ordering(x, y))
    for a, b in PAIRS:
        record(a + '_minus_' + b, *(mean(r[a] - r[b] for r in group)
                                      for group in (pred, obs)))
    for i, j in combinations(range(7), 2):
        record(f'sink_{i+1}_minus_{j+1}', *(
            mean(g[i] - g[j] for r in group for g in r['sink_intervals_ms'])
            for group in (pred, obs)))
    return out


def evaluate(forecast, observations):
    actual = physical(observations)
    require(forecast['schema'] == 'sys01-finalists-forecast-v1'
            and forecast['target'] == 'F1111', 'forecast scope')
    require(forecast['profile_identity']['p1_sha256'] == IMAGE and
            forecast['primary'] == 'central' and forecast['fit_allowed'] is False,
            'forecast identity')
    design = forecast['design']
    require(design['native_sha256'] == NATIVE and design['listener_sha256'] == LISTENER
            and design['offsets_ms'] == [150, 15150], 'prediction context')
    scenarios = forecast['scenarios']
    require(set(scenarios) == {'central', 'high', 'low', 'pressure'}, 'scenarios')
    arms = {k: v[forecast['target']]['sessions'] for k, v in scenarios.items()}
    for group in arms.values():
        require(len(group) == N, 'prediction count')
        for row in group:
            require(all(type(row[k]) in (int, float) and isfinite(row[k])
                        for k in METRICS), 'invalid prediction')
            for name, count in [('get_ms', 5), ('https_ms', 2)]:
                require(len(row[name]) == count and all(x > 0 and isfinite(x) for x in row[name]),
                        'prediction series')
            gaps = row['sink_intervals_ms']
            require(len(gaps) == 5 and all(len(g) == 7 and all(x >= 0 and isfinite(x) for x in g)
                                             for g in gaps), 'predicted deliveries')
    pred = arms['central']
    errors = {}
    for k in METRICS + ('get_ms', 'https_ms', 'sink_intervals_ms', 'get_mib_s'):
        def points(group):
            if k == 'get_mib_s':
                return [49000/v for r in group for v in r['get_ms']]
            if k == 'sink_intervals_ms':
                return [v for r in group for g in r[k] for v in g]
            if k in ('get_ms', 'https_ms'):
                return [v for r in group for v in r[k]]
            return [r[k] for r in group]
        observed = points(actual)
        missing = [i+1 for i, v in enumerate(observed) if v is None]
        errors[k] = (dict(unavailable_sessions=missing) if missing else
                     error(points(pred), observed, [points(g) for g in arms.values()]))
    # Position-specific errors are distinct from the pooled clock distributions.
    for name, n in [('get_ms', 5), ('sink_intervals_ms', 7)]:
        for i in range(n):
            def column(group):
                if n == 7:
                    return [g[i] for r in group for g in r[name]]
                return [r[name][i] for r in group]
            errors[f'{name}_{i+1}'] = error(column(pred), column(actual),
                                            [column(g) for g in arms.values()])
    return dict(schema='sys01-b9-errors-v1', sessions=N, errors=errors,
                lot_sha256=observations['lot_sha256'],
                overlap=[dict(index=i+1, observed=r['https_get'], durations_ms=r['overlap_ms'],
                              send_skew_ms=r['skew_ms']) for i, r in enumerate(actual)],
                predicted_overlap=[r['https_get'] for r in pred],
                overlap_counts=[dict(expected_get=k, predicted=sum(k in r['https_get'][i] for r in pred),
                                     observed=sum(k in r['https_get'][i] for r in actual))
                                for i, k in enumerate((1, 4))],
                rankings=contrasts(pred, actual), variant_ranking=None,
                not_identifiable=['variant ranking on one image', 'causal CPU allocation',
                                  'peak memory from endpoints', 'unmeasured periodic phases'],
                recalibrated=False, fit_allowed=False, promotion=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('forecast', 'observations'):
        parser.add_argument(name, type=Path)
        parser.add_argument(name + '_sha256')
    args = parser.parse_args()
    result = evaluate(decode(read(args.forecast, args.forecast_sha256)),
                      decode(read(args.observations, args.observations_sha256)))
    result.update(forecast_sha256=args.forecast_sha256, observations_sha256=args.observations_sha256)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
