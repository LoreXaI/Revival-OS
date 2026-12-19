"""Subtract two saved SATA-00 snapshots of the same host and port, offline."""
import argparse
import json
from pathlib import Path
from study import PERCENTILES, delta, require

TIMES = ('irq_ns', 'host_gap_ns', 'service_ns', 'gap_ns', 'issue_ns', 'stop_ns')
WIDTH = dict(version=1, enabled=1, port=1, depth=33, batch=33, cmd=6)
WIDTH.update(dict.fromkeys(TIMES, 13))
BOUNDS = [5000, 10000, 20000, 50000, 100000, 250000, 500000, 1000000, 10000000]
COMMANDS = ['ncq', 'dma', 'smart', 'check_power', 'flush', 'other']


def check_time(total, bins, peak, new_peak, key):
    """Bound the sum by the classes, accounting for an observed maximum."""
    counts = bins.copy()
    if new_peak:
        index = sum(peak > limit for limit in BOUNDS)
        require(counts[index] > 0, key)
        counts[index] -= 1
        total -= peak
    lower = [0] + [n + 1 for n in BOUNDS]
    upper = [min(n, peak) for n in BOUNDS] + [peak]
    require(all(lo <= hi or not n for lo, hi, n in zip(lower, upper, counts)), key)
    require(sum(x * n for x, n in zip(lower, counts)) <= total <=
            sum(x * n for x, n in zip(upper, counts)), key)


def parse(text):
    rows = {}
    for line in text.splitlines():
        key, *values = line.split()
        require(key not in rows and len(values) == WIDTH.get(key), key)
        require(all(v.isascii() and v.isdecimal() and int(v) < 2**64 for v in values), key)
        rows[key] = list(map(int, values))
    require(rows.keys() == WIDTH.keys(), 'incomplete')
    require(rows['version'] == rows['enabled'] == [1], 'version/disabled')
    require(rows['port'][0] < 8, 'port')
    for key in TIMES:
        count, total, peak, *bins = rows[key]
        require(count == sum(bins) and (count or peak == 0), key)
        check_time(total, bins, peak, count > 0, key)
    require(rows['batch'][0] == rows['batch'][32] == 0, 'batch size')
    require(sum(rows['batch']) == rows['service_ns'][0], 'batches')
    require(rows['gap_ns'][0] == max(0, rows['service_ns'][0] - 1), 'service gaps')
    require(rows['host_gap_ns'][0] <= max(0, rows['irq_ns'][0] - 1), 'host gaps')
    require(sum(rows['depth']) == sum(rows['cmd']) == rows['issue_ns'][0], 'commands')
    return rows


def summary(bins, labels):
    out = {'count': sum(bins), 'bins': bins}
    for p in PERCENTILES:
        if out['count']:
            cumulative = 0
            for i, value in enumerate(bins):
                cumulative += value
                if cumulative * 100 >= out['count'] * p:
                    out[f'p{p}'] = labels[i]
                    break
    return out


def compare(start, end):
    a, b = parse(start), parse(end)
    require(a['port'] == b['port'], 'port changed')
    change = {key: [delta(x, y) for x, y in zip(a[key], b[key])]
              for key in ('cmd', 'depth', 'batch')}
    out = {'port': a['port'][0], 'cmd': dict(zip(COMMANDS, change['cmd']))}
    for key in ('depth', 'batch'):
        vals = change[key]
        out[key] = summary(vals, range(33))
        out[key]['sum'] = sum(i * n for i, n in enumerate(vals))
    labels = [f'<={t}' for t in BOUNDS] + ['>10000000']
    for key in TIMES:
        # max_ns is a lifetime high water mark. Never subtract it.
        require(b[key][2] >= a[key][2], 'maximum decreased')
        total = delta(a[key][1], b[key][1])
        bins = [delta(x, y) for x, y in zip(a[key][3:], b[key][3:])]
        check_time(total, bins, b[key][2], b[key][2] > a[key][2], key)
        out[key] = summary(bins, labels) | {'sum_ns': total}
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.before.read_text(), args.after.read_text()), indent=2))
