"""Replay the TS-419P+ r4 experiment from anonymised deltas, offline only."""
import argparse
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / 'storage-concurrency-data/r4-kirkwood-windows.tsv'
LOADS = {'A': 'idle-nfs8', 'D': 'check-nfs8', 'B': 'check-nfs-free'}
DISK = {'reads': 0, 'merged': 1, 'read_sectors': 2, 'read_ms': 3,
        'writes': 4, 'write_sectors': 6, 'weighted_ms': 10, 'discards': 11,
        'flushes': 15}
CPU = 'user nice system idle iowait irq softirq steal'.split()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def delta(a, b):
    require(type(a) is int and type(b) is int and 0 <= a <= b, 'counter change')
    return b - a


def extract_window(variant, phase, samples):
    action = phase['action_start']
    start, end = phase['uptime_start'], phase['uptime_end']
    load = LOADS[phase['name']]
    require(phase['integrity_ok'] and phase['action_end'] == action and
            phase['seconds'] == 40 and action == load.split('-')[0], 'phase')
    window = [s for s in samples if start <= s['uptime'] <= end]
    require(len(window) >= 2, 'too few samples')
    first, last = window[0], window[-1]

    def identity(s):
        return (s['array_diskseq'], [(m['name'], m['diskseq']) for m in s['members']])

    for s in window:
        require(s['coherent'] and s['sync_action'] == action and
                s['degraded'] == s['mismatch_cnt'] == s['ext4_errors'] == 0 and
                s['uptime'] <= s['uptime_end'] and identity(s) == identity(first)
                and s['array_diskseq'] is not None and
                len(s['members']) == len({m['name'] for m in s['members']}) == 2 and
                all(m['state'] == 'in_sync' and m['diskseq'] is not None
                    for m in s['members']), 'unstable snapshot')

    def counters(s):
        # Whitelist. Never copy device names, timestamps, process or health records.
        out = {k + '_ticks': s['cpu'][i] for i, k in enumerate(CPU)}
        for k in ('storage', 'eth'):
            out['irq_' + k] = s['irq'][k]
            out['soft_' + k] = s['softirq'][k]
        out['md_read_sectors'] = s['array_stat'][2]
        out['check_kib'] = s['done_kib'] if action == 'check' else 0
        for role, member in enumerate(s['members']):
            for field, offset in DISK.items():
                out[f'm{role}_{field}'] = member['stat'][offset]
        return out

    for a, b in zip(window, window[1:]):
        require(a['uptime_end'] < b['uptime'], 'sample order')
        left, right = counters(a), counters(b)
        for k in left:
            delta(left[k], right[k])
    left, right = counters(first), counters(last)
    return dict(variant=variant, window=int(phase['trial']), load=load,
                samples=len(window), elapsed_s=round(last['uptime'] - first['uptime'], 3),
                first_span_s=round(first['uptime_end'] - first['uptime'], 3),
                last_span_s=round(last['uptime_end'] - last['uptime'], 3),
                overhang_s=round(max(0, last['uptime_end'] - end), 3),
                **{k: delta(left[k], right[k]) for k in left})


def extract(root):
    for variant in 'ADB':
        d = root / ('results-' + variant.lower())
        samples = read_jsonl(d / 'samples.jsonl')
        for phase in read_jsonl(d / 'phases.jsonl'):
            yield extract_window(variant, phase, samples)


def rates(row, ref):
    for k in ('variant', 'window', 'load', 'samples'):
        require(str(row[k]) == ref[k], k)
    require(ref['integrity_ok'] == '1' and ref['seconds'] == '40', 'reference')
    t = row['elapsed_s']
    require(0 < t <= 40 and row['samples'] >= 2, 'elapsed')
    for k, v in row.items():
        if k not in ('variant', 'load'):
            require(v >= 0, k)
    ticks = sum(row[k + '_ticks'] for k in CPU)
    busy = ticks - row['idle_ticks'] - row['iowait_ticks']
    require(ticks > 0 and abs(ticks / 100 - t) < 1, 'tick coverage')
    for name, count in [('cpu_busy_pct', busy), ('softirq_pct', row['softirq_ticks']),
                        ('iowait_pct', row['iowait_ticks'])]:
        require(round(100 * count / ticks, 2) == float(ref[name]), name)
    if row['load'].startswith('check'):
        require(round(row['check_kib'] / 1024 / t, 3) == float(ref['raid_MiB_s']), 'check')
    else:
        require(row['check_kib'] == 0 and ref['raid_MiB_s'] == '-', 'idle')

    def both(field):
        return row['m0_' + field] + row['m1_' + field]

    io = both('reads') + both('writes')
    mib = (both('read_sectors') + both('write_sectors')) / 2048
    irq = row['irq_storage']
    require(io > 0 and mib > 0 and both('reads') > 0, 'no payload')
    values = dict(elapsed_s=t, storage_irq_s=irq/t, eth_irq_s=row['irq_eth']/t,
                  rw_io_s=io/t, irq_per_rw=irq/io, member_MiB_s=mib/t,
                  md_read_MiB_s=row['md_read_sectors']/2048/t,
                  KiB_per_rw=mib*1024/io, storage_irq_MiB=irq/mib,
                  cpu_s_GiB=busy/100*1024/mib, read_ms_io=both('read_ms')/both('reads'),
                  weighted_inflight=both('weighted_ms')/1000/t,
                  soft_ms_s=row['softirq_ticks']*10/t)
    return {k: row[k] for k in ('variant', 'window', 'load')} | {
        k: round(v, 5) for k, v in values.items()}


def replay(rows):
    with REFERENCE.open() as f:
        refs = list(csv.DictReader(f, delimiter='\t'))
    require(len(rows) == len(refs) == 15, 'incomplete campaign')
    return [rates(row, ref) for row, ref in zip(rows, refs)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extract', type=Path, help='local archived r4 campaign directory')
    args = parser.parse_args()
    rows = (list(extract(args.extract)) if args.extract else
            json.loads((HERE / 'r4-deltas.json').read_text()))
    results = replay(rows)
    if args.extract:
        print(json.dumps(rows, indent=2, allow_nan=False))
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=results[0], delimiter='\t',
                                lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)


if __name__ == '__main__':
    main()
