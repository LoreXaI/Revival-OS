"""Descriptive MD512 cost against the matched MD128, from the frozen local series."""
from pathlib import Path
import json
import runpy
import sys

here = Path(__file__).resolve().parent
replay = runpy.run_path(str(here / 'replay.py'))['replay']


def report():
    meta = json.loads((here / 'manifest.json').read_text())['series']
    data = {}
    for name in ('local', 'stop16x64'):
        block = json.loads((here / (name + '.json')).read_text())
        rows, pairs = replay(block, meta[name])
        out = []
        for order, (i, j), pair in zip(
                ['ascending', 'descending'], [(2, 3), (7, 6)], pairs[512], strict=True):
            a, b = rows[i], rows[j]
            x, y = [block['rows'][k]['reader'] for k in (i, j)]
            ticks = x['step_ns'], y['step_ns']
            useful = x['bytes_B']
            assert a['cap'] == 128 and b['cap'] == 512 and useful == y['bytes_B']
            extra = (b['extra_KiB'] - a['extra_KiB']) * 1024
            assert extra == pair['extra_sectors'][0] * 512
            match = dict(order=order, useful_B=useful, extra_B=int(extra),
                         margin_B=pair['extra_sectors'][1] * 512, extra_pct_useful=100 * extra / useful,
                         reads_delta=sum(b['members']['members'][d]['reads'] -
                                         a['members']['members'][d]['reads'] for d in ('rd0', 'rd1')),
                         irq7042_delta=b['counters']['irq7042'] - a['counters']['irq7042'],
                         reader_cpu_delta_ms=(y['cpu_ns'] - x['cpu_ns']) / 1e6,
                         global_busy_delta_ms_MiB=pair['busy_ms_MiB'][0],
                         global_margin_ms_MiB=pair['busy_ms_MiB'][1],
                         elapsed_delta_ms=(sum(ticks[1]) - sum(ticks[0])) / 1e6)
            if name == 'local':
                # Retrospective slices of the same dose, never independent trials.
                match['tail_delta_ms'] = {}
                for start in [16, 32]:
                    def tail(reader):
                        return sum(reader['step_ns'][start:]) / 1e6
                    aa = [tail(r['reader']) for r in block['rows'][:2]]
                    match['tail_delta_ms'][str(start)] = dict(md512_minus_md128=tail(y) - tail(x),
                                                            aa_spread=abs(aa[1] - aa[0]))
            out.append(match)
        data[name] = out
    return data


if __name__ == '__main__':
    text = json.dumps(report(), indent=2, allow_nan=False, sort_keys=True) + '\n'
    if sys.argv[1:] == ['--print']:
        sys.stdout.write(text)
    elif text != (here / 'cost.json').read_text():
        raise ValueError('cost report mismatch')
    else:
        print('MD512 vs MD128, two orders in each geometry verified')
