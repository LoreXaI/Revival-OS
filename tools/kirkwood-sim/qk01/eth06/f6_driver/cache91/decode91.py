# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode a frozen cache91-v1 sysfs page for one owned window, offline."""
import json
from pathlib import Path
import sys

BASE = ('valid rejected pre post pre_empty post_empty gets batches heads failed puts flushes '
        'referenced fclone poison high with_bulk empty_bulk with_flush high_flush '
        'opportunities shortfall opportunity_bulk shortfall_bulk').split()
EXTRA = 'pages miss first roll changed small emergency tx_napi tx_stock tx_missing tx_error'.split()
TIMES = 'plain special alloc drain boundary pair'.split()
CLOCK = 'count total low high errors zeros'.split()


def require(value, label):
    if not value:
        raise ValueError(label)


def decode(raw, index, profile, generation, mode):
    require(len(raw) < 4096 and raw.endswith(b'\n'), 'page')
    rows = iter(raw.decode('ascii').splitlines())

    def row(tag, count):
        parts = next(rows, '').split(' ')
        require(len(parts) == count + 1 and parts[0] == tag and
                all(x.isdecimal() and len(x) <= 20 and int(x) < 2**64 for x in parts[1:]), tag)
        return list(map(int, parts[1:]))

    i, p, g, m, rate, ticks, hz = row('cache91-v1', 7)
    require((i,p,g,m) == (index,profile,generation,mode) and i > 0 and
            p < 8 and 0 < g < 2**32 and 1 <= m <= 6, 'identity')
    rate_ok = rate in (200000000,166666667) and hz == 100 and ticks == rate//hz
    report = dict(ifindex=i, profile=p, generation=g, mode=m, mac_hz=rate,
                  ticks_per_jiffy=ticks, hz=hz, rate_consistent=rate_ok, fit_allowed=False)
    arms = [dict(zip(BASE,row(tag,len(BASE)))) for tag in ('reclaim','refill')]
    for tag, a in zip(('tx','rx'),arms):
        a.update(zip(EXTRA,row(tag,len(EXTRA))))
        bins = {name:dict(zip(CLOCK,row(f'{tag}-{j}',6))) for j,name in enumerate(TIMES)}
        work = [row(f'{tag}-w{j}',4) for j in range(2)]
        require(a['gets']+a['post']+32*a['flushes'] == a['pre']+a['heads']+a['puts'], 'head balance')
        require(a['failed']<=a['batches'] and a['batches']-a['failed'] <= a['heads'] <=
                16*(a['batches']-a['failed']), 'bulk')
        require(a['first']+a['roll']<=a['pages'] and a['changed']<=a['roll'] and
                max(a['small'],a['emergency'])+a['miss']<=a['pages'], 'page boundaries')
        for total, x, y, both in [('valid','pre_empty','with_bulk','empty_bulk'),
                                  ('valid','high','with_flush','high_flush'),
                                  ('opportunities','shortfall','opportunity_bulk','shortfall_bulk')]:
            require(a[both]<=min(a[x],a[y]) and a[x]+a[y]-a[both]<=a[total]<=a['valid'], 'intersection')
        due = lambda n: (n+6)//7
        expected = [(a['valid']+30)//31 if m==2 else 0,
                    due(a['batches']) if m==3 else 0, due(a['flushes']) if m==3 else 0,
                    due(a['first']+a['roll']) if m==3 else 0, due(a['valid']) if m>=4 else 0]
        counts = []
        for b in bins.values():
            n = b['count']
            require(b['zeros']<=n and b['low']<=b['high'] and
                    b['low']*n <= b['total'] <= b['high']*n and
                    (n or not b['high']) and (not n or bool(b['zeros']) == (b['low']==0)), 'timing')
            counts.append(n+b['errors'])
        require([sum(counts[:2])]+counts[2:] == expected, 'sampling coverage')
        require(not any(map(any,work)) or m==2, 'inactive work')
        limits = a['gets'],a['puts'],a['pages'],a['tx_stock']+a['tx_napi']
        require(all(sum(col)<=limit for col,limit in zip(zip(*work),limits)), 'sampled work')
        valid = not a['rejected'] and not any(b['errors'] for b in bins.values())
        a.update(timing=bins, sampled_work=work, unit='ns' if m>=5 else 'ticks',
                 timing_usable=valid and any(counts) and (m>=5 or rate_ok))
        report[tag] = a
    require(next(rows,None) is None,'extra rows')
    return report


if __name__ == '__main__':
    print(json.dumps(decode(Path(sys.argv[1]).read_bytes(), *map(int,sys.argv[2:])),indent=2))
