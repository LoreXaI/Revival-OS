"""Paired copybreak counterfactuals, synthetic local softirq, pre-MEM-T0."""
import argparse
import csv
import inspect
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if not (ROOT / 'campaign.py').exists():
    sys.path.insert(0, str(ROOT / 'main'))
import campaign as m
from model import pages

MS = 1_000_000
POLLS = 32
CAPS = (8, 32, 64, 128)
CUTS = (64, 96, 128, 192, 256, 384, 512)
PATTERNS = {
    'ack': (60,) * 16,
    'options': (66, 74, 86, 98) * 4,
    'ack-data': (60, 1514, 66, 1514) * 4,
    'stair': (60, 64, 66, 74, 86, 98, 120, 128, 144, 192, 256, 320, 384, 512, 768, 1514),
}


def releases(name):
    """Fixed size and timing. Paired treatments preserve the lifetime histogram."""
    sizes = PATTERNS[name]
    for us in (0, 100, 1000, 5000, 20000):
        yield f'all-{us}us', (us * 1000,) * len(sizes)
    if name == 'ack':
        groups = {'packed': range(4), 'spread': range(0, 16, 4)}
    else:
        ranks = sorted(range(16), key=sizes.__getitem__)
        groups = {'small-long': ranks[:8], 'large-long': ranks[8:]}
    for kind, long in groups.items():
        yield kind, tuple(MS * 20 if i in long else MS // 10 for i in range(16))


def replay(name, hold):
    sizes = PATTERNS[name]
    frames = [(n, h, False, False) for n, h in zip(sizes, hold, strict=True)]
    events = [(i * MS, frames) for i in range(POLLS)]
    bg = [(0, 0, MS // 4)] * POLLS

    def execute(v, capacity, cut=0):
        case = ({}, events, bg, dict(horizon_ns=POLLS * MS, copybreak=cut))
        x = m.run(case, v, capacity)
        copied = [s for s in sizes if s <= cut]
        assert x['packets'] == POLLS * len(frames) and not x['errors']
        assert x['bytes'] == POLLS * sum(sizes)
        assert x['copies'] == POLLS * len(copied)
        assert x['copy_bytes'] == POLLS * sum(copied)
        assert x['inflight_area'] + x['tail_area'] == POLLS * sum(hold)
        if v == 'R3':
            assert x['frag'] == x['copies']
        return x

    r0, r1 = execute('R0', 0), execute('R1', 0)
    yield 0, 0, r0, r0, r1, None
    yield 0, 0, r1, r0, r1, None
    for cap in CAPS:
        r2 = execute('R2', cap)
        yield 0, 0, r2, r0, r1, r2
        seen = {}
        for cut in CUTS:
            # Only size <= copybreak changes the model. Preserve aliases in the CSV.
            mask = tuple(s <= cut for s in sizes)
            if mask not in seen:
                seen[mask] = (cut, execute('R3', cap, cut))
            canonical, value = seen[mask]
            yield cut, canonical, value, r0, r1, r2


def tie(cpu, total, price, count):
    """Maximum linear copy charge in ns/B, holding other prices constant."""
    return round((cpu - total + price * count) / count, 6) if count else None


def row(name, release, scale, cut, canonical, x, r0, r1, r2):
    k = x[scale]
    cpu, price = k['cpu'], m.COSTS[scale][-1]
    result = dict(pattern=name, release=release, scale=scale,
                  cut=cut, canonical=canonical, ns_per_byte=price)
    for field in ('series', 'cap', 'packets', 'bytes', 'copies', 'copy_bytes', 'frag',
                  'pages', 'alloc', 'map', 'unmap', 'ring_full', 'peak_pages',
                  'peak_frags', 'peak_bytes', 'rest_bytes', 'end_held'):
        result[field] = x[field]
    result.update(cpu_ns=cpu, ns_per_packet=round(cpu / x['packets'], 6),
                  ms_per_MiB=round(cpu * (1 << 20) / x['bytes'] / 1e6, 6),
                  poll_p99_ns=k['p99'], maximum_ns=k['maximum'], rx99_ns=k['rx'],
                  gate_R0='|'.join(m.qualify(x, r0, scale)),
                  gate_R1='|'.join(m.qualify(x, r1, scale)))
    for ref, label in ((r1, 'R1'), (r2, 'R2')):
        base = ref[scale]['cpu'] if ref else None
        result[f'tie_{label}_ns_B'] = (tie(base, cpu, price, x['copy_bytes'])
                                         if ref and cut else None)
        for metric, delta in (
            ('cpu_ns', cpu - base if ref else None),
            ('peak_B', x['peak_bytes'] - ref['peak_bytes'] if ref else None),
            ('rest_B', x['rest_bytes'] - ref['rest_bytes'] if ref else None),
        ):
            result[f'delta_{metric}_{label}'] = delta
    return result


def summarize(rows, dest):
    # Predefined contrasts, no selection using the best observed threshold.
    pairs = [dict(pattern=r['pattern'], release=r['release'],
                  **{k: r[k] for k in ('delta_peak_B_R1', 'delta_peak_B_R2',
                                      'delta_cpu_ns_R1', 'delta_cpu_ns_R2',
                                      'tie_R1_ns_B', 'tie_R2_ns_B', 'gate_R0')})
             for r in rows if r['cap'] == 32 and r['cut'] == 128 and r['scale'] == 'middle'
             and r['pattern'] in ('ack', 'ack-data') and r['release'] in
             ('all-100us', 'all-20000us', 'packed', 'spread', 'small-long', 'large-long')]
    stats = {}
    for scale in m.COSTS:
        # Count each action once per workload and ptr_ring capacity.
        group = [r for r in rows if r['scale'] == scale and r['cut'] == r['canonical']
                 and r['series'] == 'R3']
        passed = [r for r in group if not r['gate_R0']]
        stats[scale] = dict(actions=len(group), eligible=len(passed),
                            cpu_win_R1=sum(r['delta_cpu_ns_R1'] < 0 for r in passed),
                            cpu_win_R2=sum(r['delta_cpu_ns_R2'] < 0 for r in passed),
                            both_cpu=sum(max(r['delta_cpu_ns_R1'], r['delta_cpu_ns_R2']) < 0 for r in passed),
                            peak_win_R1=sum(r['delta_peak_B_R1'] < 0 for r in passed),
                            peak_win_R2=sum(r['delta_peak_B_R2'] < 0 for r in passed),
                            best_tie_R1_ns_B=max((r['tie_R1_ns_B'] for r in passed
                                                  if r['copies']), default=None))
    return dict(schema='mem01-copy-v1', synthetic=True, calibration='pre-MEM-T0',
                workloads=len(PATTERNS) * 7, expanded=len(rows) // len(m.COSTS),
                replays=sum(r['cut'] == r['canonical'] for r in rows) // len(m.COSTS),
                cost_rows=len(rows), by_scale=stats, pairs=pairs,
                prices=m.COSTS, sha256={
                    'results.csv': m.digest((dest / 'results.csv').read_bytes()),
                    'study.py': m.digest(Path(__file__).read_bytes()),
                    'model/pages.py': m.digest(Path(pages.__file__).read_bytes()),
                    'campaign_functions': m.digest(m.enc([inspect.getsource(f) for f in
                                                          (m.cost, m.q, m.run, m.qualify)]))})


def main(dest):
    dest.mkdir(parents=True, exist_ok=True)
    data = [row(name, release, scale, *arm)
            for name in PATTERNS for release, hold in releases(name)
            for arm in replay(name, hold) for scale in m.COSTS]
    assert len(data) == len(PATTERNS) * 7 * (2 + len(CAPS) * (1 + len(CUTS))) * len(m.COSTS)
    with (dest / 'results.csv').open('w', newline='') as fp:
        out = csv.DictWriter(fp, fieldnames=data[0], lineterminator='\n')
        out.writeheader()
        out.writerows(data)
    summary = summarize(data, dest)
    (dest / 'summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(summary['replays'], 'replays,', summary['cost_rows'], 'cost rows,',
          summary['sha256']['results.csv'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest', type=Path)
    main(parser.parse_args().dest)
