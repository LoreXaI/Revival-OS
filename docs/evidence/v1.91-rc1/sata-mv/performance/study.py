"""Offline r4 observations and a separate open-loop coalescing model."""
import argparse
import csv
import json
from pathlib import Path
from random import Random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import replay
from replay import delta, require

PROFILES = {'A': (0, 0), 'B': (2, 50), 'C': (2, 100), 'D': (4, 100), 'E': (4, 250)}
PERCENTILES = (50, 95, 99)


def extract(root, rows):
    """Only add fields not already published by the main r4 replay."""
    out = []
    for md in 'ADB':
        d = root / ('results-' + md.lower())
        samples = replay.read_jsonl(d / 'samples.jsonl')
        for phase in replay.read_jsonl(d / 'phases.jsonl'):
            row = replay.extract_window(md, phase, samples)
            require(row == rows[len(out)], 'different r4 campaign')
            keep = [s for s in samples if phase['uptime_start'] <= s['uptime'] <= phase['uptime_end']]
            extra = dict(variant=md, window=row['window'])
            for key, getter in [('irq_cesa', lambda s: s['irq']['cesa']),
                                ('md_write_sectors', lambda s: s['array_stat'][6])]:
                extra[key] = sum(delta(getter(a), getter(b)) for a, b in zip(keep, keep[1:]))
            for name in ('telemetry', 'ssh_dir'):
                require(phase[name + '_errors'] == 0, name)
                extra[name + '_us'] = sorted(round(ms * 1000) for ms in phase[name + '_ms'])
            out.append(extra)
    return out


def percentiles(name, values, unit):
    times = sorted(values)
    require(times and all(type(t) is int and t >= 0 for t in times), name)
    return {f'{name}_p{p}_{unit}': times[(p * len(times) - 1) // 100] for p in PERCENTILES}


def observations(rows, extra):
    rates = replay.replay(rows)
    with replay.REFERENCE.open() as f:
        refs = list(csv.DictReader(f, delimiter='\t'))
    for row, more, rate, ref in zip(rows, extra, rates, refs, strict=True):
        require((row['variant'], row['window']) == (more['variant'], more['window']), 'key')
        dt = row['elapsed_s']
        busy = sum(row[k + '_ticks'] for k in replay.CPU if k not in ('idle', 'iowait')) / 100
        gib = (row['md_read_sectors'] + delta(0, more['md_write_sectors'])) / 2**21
        require(gib > 0, 'logical bytes')
        record = dict(md_variant=row['variant'], window=row['window'], load=row['load'],
                      elapsed_s=dt, storage_irq_s=rate['storage_irq_s'], eth_irq_s=rate['eth_irq_s'],
                      cesa_irq_s=round(delta(0, more['irq_cesa']) / dt, 5),
                      cpu_busy_s=busy, cpu_s_member_GiB=rate['cpu_s_GiB'],
                      cpu_s_md_GiB=round(busy / gib, 5),
                      weighted_inflight=rate['weighted_inflight'])
        for m in ['m0', 'm1']:
            record[m + '_weighted_inflight'] = round(row[m + '_weighted_ms'] / 1000 / dt, 5)
        for k, n in [('telemetry', 14), ('ssh_dir', 5)]:
            times = more[k + '_us']
            require(len(times) == n, k)
            record[k + '_n'] = n
            record.update(percentiles(k, times, 'us'))
        require(record['telemetry_p95_us'] == round(float(ref['native_p95_ms']) * 1000), 'p95')
        yield record


def simulate(times, count, timeout):
    """Microsecond timestamps. Timer wins ties. Flush pending events after input."""
    require(0 <= count <= 255 and 0 <= timeout <= 111848, 'unsupported configuration')
    require(times and times[0] >= 0 and times == sorted(times), 'times')
    if not count or not timeout:
        return len(times), [0] * len(times)
    waits = []
    batches = 0
    start = 0
    while start < len(times):
        deadline = times[start] + timeout
        stop = start + 1
        while stop < min(len(times), start + count) and times[stop] < deadline:
            stop += 1
        ready = times[stop - 1] if stop - start == count else deadline
        waits.extend(ready - t for t in times[start:stop])
        batches += 1
        start = stop
    return batches, waits


def scenarios(n, duration):
    for burst, step in [(1, 0), (2, 10), (4, 10), (4, 75), (4, 175)]:
        yield f'{burst}x{step}', [(i // burst) * burst * duration // n + step * (i % burst)
                                 for i in range(n)]
    rng = Random(7042)
    yield 'iid7042', sorted(int(duration * rng.random()) for _ in range(n))


def model(rows):
    anchor, = [r for r in rows if (r['variant'], r['window']) == ('B', 4)]
    n = sum(anchor[m + '_' + k] for m in ('m0', 'm1') for k in ('reads', 'writes'))
    duration = round(anchor['elapsed_s'] * 1_000_000)
    require((n, duration) == (7072, 31_250_000), 'anchor')
    for scenario, times in scenarios(n, duration):
        for profile, (count, usecs) in PROFILES.items():
            batches, waits = simulate(times, count, usecs)
            require(len(waits) == n and max(waits) <= usecs, 'wait bound')
            saved = n - batches
            yield dict(scenario=scenario, profile=profile, count=count, usecs=usecs,
                       events=n, model_irqs=batches, fewer_pct=round(100 * saved / n, 4),
                       events_per_irq=round(n / batches, 4), mean_wait_us=round(sum(waits) / n, 4),
                       **percentiles('wait', waits, 'us'), max_wait_us=max(waits),
                       mean_pending=round(sum(waits) / duration, 6),
                       us_per_saved_irq_for_1pp=round(duration / 100 / saved, 3) if saved else '-')


def write(records):
    rows = list(records)
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter='\t', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--extract', type=Path, help='local archive of the original r4 campaign')
    mode.add_argument('--model', action='store_true')
    args = parser.parse_args()
    base = json.loads((HERE.parent / 'r4-deltas.json').read_text())
    if args.model:
        write(model(base))
    elif args.extract:
        extras = extract(args.extract, base)
        list(observations(base, extras))
        print(json.dumps(extras, indent=2, allow_nan=False))
    else:
        write(observations(base, json.loads((HERE / 'r4-extra.json').read_text())))
