# SPDX-License-Identifier: GPL-3.0-or-later
"""OPT-03. CPU globale del TS-419P+ senza traffico applicativo di prova."""
import json
from pathlib import Path
import sys

ORDER = 'user nice system idle iowait irq softirq steal'.split()


def check(ok, why):
    if not ok:
        raise ValueError(why)


def fields(obj, names):
    check(type(obj) is dict and obj.keys() == set(names.split()), 'campi inattesi')


def unique(items):
    result = dict(items)
    check(len(items) == len(result), 'campo duplicato')
    return result


def natural(x):
    return type(x) is int and 0 <= x < (1 << 64)


def delta(left, right):
    ticks = [b - a for a, b in zip(left['cpu'], right['cpu'])]
    total = sum(ticks)
    busy = total - ticks[3] - ticks[4]
    span = right['uptime_cs'] - left['uptime_cs']
    tasks = right['processes'] - left['processes']
    check(min(ticks) >= 0 and tasks >= 0, 'contatore regredito')
    check(total > 0 and span > 0 and abs(total - span) <= 100,
          'clock o totale incompatibile con un solo core a USER_HZ 100')
    return dict(elapsed_cs=span, ticks=dict(zip(ORDER, ticks)), tasks=tasks,
                busy_ticks=busy, total_ticks=total, busy_pct=round(100*busy/total, 6),
                iowait_pct=round(100*ticks[4]/total, 6))


def window(edges, periods):
    check(type(edges) is list and len(edges) == periods+1, 'numero di bordi')
    for row in edges:
        fields(row, 'uptime_cs cpu processes')
        check(natural(row['uptime_cs']) and natural(row['processes'])
              and type(row['cpu']) is list and len(row['cpu']) == len(ORDER)
              and all(map(natural, row['cpu'])), 'bordo incompleto')
    total = delta(edges[0], edges[-1])
    if periods == 1:  # P4, due punti racchiusi da letture dell'uptime
        return total
    intervals = [delta(a, b) for a, b in zip(edges, edges[1:])]
    check(all(2990 <= d['elapsed_cs'] < 3800 for d in intervals)
          and -10 <= total['elapsed_cs'] - periods*3000 < 800, 'cadenza di 30 s')
    total['intervals'] = intervals
    return total


def replay(samples):
    fields(samples, 'schema cpu_order p4_derived_closed c96_open ordinary')
    check(samples['schema'] == 'opt03-idle-cpu-v1' and samples['cpu_order'] == ORDER,
          'schema e unità')
    old, legacy = samples['p4_derived_closed'], samples['c96_open']
    fields(old, 'duration_bounds_ns edges')
    fields(legacy, 'edges')
    p4 = window(old['edges'], 1)
    bounds = old['duration_bounds_ns']
    check(bounds == [299990000000, 300020000000] and all(map(natural, bounds))
          and p4.pop('elapsed_cs') == 30000, 'limiti temporali P4')
    p4['duration_bounds_ns'] = bounds
    c96 = window(legacy['edges'], 5)
    for result, ticks, tasks in (
            (p4, [875, 0, 1838, 27272, 1, 0, 14, 0], 4444),
            (c96, [498, 0, 1027, 13560, 0, 0, 8, 0], 2376)):
        check(list(result['ticks'].values()) == ticks and result['tasks'] == tasks,
              'riferimento storico cambiato')
    check(c96['elapsed_cs'] == 15095, 'durata storica')
    new = samples['ordinary']
    fields(new, 'closed open')
    result = {}
    for key in ('closed', 'open'):
        row = new[key]
        if row is None:
            result[key] = None
            continue
        fields(row, 'edges view operator_confirmed block_io_zero standby guards_ok')
        check(row['view'] == ('overview' if key == 'open' else 'closed'), 'vista')
        for field in ('operator_confirmed', 'block_io_zero', 'standby', 'guards_ok'):
            check(row[field] is True, field)
        result[key] = window(row['edges'], 4)
    if all(result.values()):
        check(new['closed']['edges'][-1]['uptime_cs'] < new['open']['edges'][0]['uptime_cs'],
              'finestre non ordinate')
    return dict(p4_derived_closed=p4, c96_open=c96, ordinary=result,
                ordinary_windows=sum(x is not None for x in result.values()),
                causal_comparison=False)


def render(raw):
    return json.dumps(replay(json.loads(raw, object_pairs_hook=unique)),
                      indent=2, sort_keys=True, allow_nan=False) + '\n'


if __name__ == '__main__':
    print(render(Path(sys.argv[1]).read_bytes()), end='')
