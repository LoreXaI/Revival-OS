# SPDX-License-Identifier: GPL-3.0-or-later
"""Second-reader sensitivity with the same GROW-FINAL-01 and ALIGN clocks."""
import json
from statistics import median
import sys
from unittest.mock import patch

from align01 import mixed, paired
from pipeline01 import concurrency
from .model import dual, load, require

MODES = dict(G512=16384, M16=16384, M8=8192, M4=4096, M2=2048, M1=1024)
GEOMETRIES = ((1,0), (2,320))
COLUMNS = 'both_MiBs main_MiBs peer_MiBs first_peer_ms max_peer_gap_ms jumps'.split()


def trial(mode, kib, page, ports, q, pattern, delay):
    # The first wide I/O starts 32 pages beyond its marker.
    start = kib + 4*(page+32)
    require(start%128 == 0 and page in (32,64) and 1024<=kib<=16384, 'grid')
    if pattern == 'streaming':
        kw = mixed.SCENARIOS[pattern]
        with patch.object(mixed,'START',start), patch.object(paired,'START',start):
            profile = mixed.trial('B' if mode=='G512' else '256',ports,q,
                                  calendar=paired.plan,delay_us=delay,**kw)
        data = [profile[k] for k in mixed.COLUMNS[:8]]
    else:
        require(pattern in ('early','short','skew'),'scenario')
        data = dual('G512' if mode=='G512' else 'E256',ports,q,delay,
                    pattern!='skew',[start//64]*2)
    return [data[0],*data[1],data[2][1],data[4][1],sum(data[7])]


def contrast(r, b):
    return [round(100*(r[0]/b[0]-1),4), round(r[3]-b[3],4), r[5], b[5]]


def summarize(rows, base, shifts):
    values = [contrast(r,b) for r,b in zip(rows,base,strict=True)]
    rates, first, _, _ = zip(*values)
    gaps = [r[4] for r in rows if r[4] is not None]
    return dict(losses=sum(x<-.1 for x in rates), slower=sum(x>1 for x in first),
                faster=sum(x< -1 for x in first),
                both_pct=[min(rates),median(rates),max(rates)],
                first_ms=[min(first),median(first),max(first)],
                worst_first_us=shifts[first.index(max(first))],
                worst_rate_us=shifts[rates.index(min(rates))],
                max_peer_gap_ms=max(gaps,default=None))


def group(modes, page, ports, q, pattern, archive, streaming):
    key = f'{ports}-{q}-{pattern}'
    shifts = list(range(50000,70001,1000)) if pattern=='early' else archive['shifts_us'].get(pattern,[0])
    rows = {m:[trial(m,kib,page,ports,q,pattern,u) for u in shifts] for m,kib in modes.items()}
    if page==64 and pattern!='early':
        if pattern=='streaming':
            for m, index in [('G512','B'), ('M16','256')]:
                ref = streaming['rows'][key]['rows'][index]
                require(rows[m][0]==[ref[0],*ref[1],ref[2][1],ref[4][1],sum(ref[7])],key)
        else:
            require([contrast(r,b) for r,b in zip(rows['M16'],rows['G512'],strict=True)]
                    ==archive['groups'][key]['256']['points'],key)
    comparisons = {ref:{m:summarize(data,rows[ref],shifts) for m,data in rows.items() if m!=ref}
                   for ref in ('G512','M16')}
    return dict(us=shifts,rows=rows,against=comparisons)


def onset(modes, page, ports, q):
    """Read the fixed-clock READ events before any second reader or large grant."""
    times = {}
    markers = {kib + 4*page for kib in modes.values()}
    pop = concurrency.heappop

    def observe(heap):
        event = pop(heap)
        if len(event)==4 and event[1:3]==(1,0) and event[3] in markers:
            times[event[3]] = round(event[0]/1000)
        return event

    with patch.object(concurrency, 'heappop', observe):
        trial('G512',16384,page,ports,q,'short',1000000)
    require(times.keys()==markers and max(times.values())<1000000,'timestamps')
    results = {}
    for mode,kib in modes.items():
        if mode=='G512':
            continue
        start = times[kib+4*page]
        shifts = list(range(start+1000,start+21000,1000))
        pair = {m:[trial(m,modes[m],page,ports,q,'short',u) for u in shifts]
                for m in ['G512',mode]}
        results[mode] = dict(start_us=start,us=shifts,rows=pair,
                             vs_G512=summarize(pair[mode],pair['G512'],shifts))
    return results


def relative(modes):
    return {f'p{page}-{ports}-{q}':onset(modes,page,ports,q)
            for page in (64,32) for ports,q in GEOMETRIES}


def report(extras=()):
    pins = {}
    archive = load('align-01','offsets',pins)
    streaming = load('align-01','paired',pins)
    modes = dict(MODES)
    for k in extras:
        if k not in modes.values():
            modes[f'M{k/1024:g}']=k
    return dict(columns=COLUMNS,threshold_KiB=modes,inputs=pins,relative=relative(modes),groups={
        f'p{page}-{ports}-{q}-{pattern}':group(modes,page,ports,q,pattern,archive,streaming)
        for page in (64,32) for ports,q in GEOMETRIES for pattern in ('early','short','skew','streaming')
    })


if __name__ == '__main__':
    print(json.dumps(report(map(int,sys.argv[1:])),sort_keys=True,separators=(',',':'),allow_nan=False))
