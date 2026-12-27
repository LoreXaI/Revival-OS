# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched page sensitivity. No retuning of historical controls."""
from collections import Counter
import json
from pathlib import Path
from .f6_pages90 import CASES, MODES, read_grid, pack, require, FRAG, ALLOC, FREE
from .f6_ablation import OFF, ON
from .f6_factor import frontier
from .f6_price90 import reduce as prices
from .f6_tails90 import label, distribution
from .f5_84.freeze import digest

RT = MODES[1:]


def rank(rows,original,cases):
    cpu = {m:sum(r[m][0] for r in rows) for m in RT}
    order = sorted(RT,key=cpu.get)
    best = order[0]
    hot = sum(min(r[k][0] for k in RT) for r in rows)
    panel = {}
    fronts = Counter(m for r in rows for m in frontier({k:r[k] for k in RT}))
    for mode in RT:
        results = Counter()
        changes = []
        shifts = []
        prices_count = Counter()
        losses = []
        for i,(current,base,case) in enumerate(zip(rows,original,cases,strict=True),1):
            delta,old = [[v-b for v,b in zip(block[mode],block[OFF],strict=True)]
                         for block in (current,base)]
            a,b = label(old),label(delta)
            results[b]+=1
            if a!=b:
                changes.append([i,a,b])
            if b=='loss':
                prices_count[case[3]]+=1
                losses.append(i)
            service = delta[1:3]+delta[4:]
            previous = old[1:3]+old[4:]
            shifts.append((i,max(abs(y-x) for x,y in zip(previous,service,strict=True))))
            for t in (1000,10000,100000):
                if max(service)>=t:
                    results['service_loss_ge_'+str(t)]+=1
            results['max_service_loss_ns'] = max(results['max_service_loss_ns'],*service)
        panel[mode] = dict(counts=results,front=fronts[mode],cpu_ns=cpu[mode],
                           loss_ids=losses,loss_profiles=prices_count,
                           changes=changes,service_abs_shift_ns=distribution(shifts))
    return dict(order_cpu=order,ideal_gain_pct=100*(cpu[best]-hot)/cpu[best],modes=panel)


def pages(blocks,source):
    raw = source.read_bytes()
    require(digest(raw)=='1e4bd1f2b6cd92608d5f3ac1ea86b2680e9a6d7914e7e34e8c97bab38e1a1398',
            'page replay drift')
    batch = json.loads(raw)
    require(len(batch)==364*len(CASES),'grid')
    cases = [b['case'] for b in blocks]
    base = [{m:b['rows'][m]['cost'] for m in MODES} for b in blocks]
    output = dict(smooth=rank(base,base,cases))
    for variant,params in CASES.items():
        subset = [b for b in batch if b['profile']==variant]
        require([b['id'] for b in subset]==list(range(1,365)), 'pair ids')
        rows,detail = [],[]
        for b in subset:
            values = b['results']
            require(set(values)==set(MODES),'missing key')
            rows.append({m:v[0] for m,v in values.items()})
            states = [v[1] for v in values.values()]
            require(len({tuple(z[:2]) for z in states})==1,'unpaired input')
            require(not any(z[3] for z in states),'unexpected recycling')
            detail.append([b['id'],*states[0][:2],
                *[v for k in (2,4) for v in (min(z[k] for z in states),max(z[k] for z in states))]])
        score = rank(rows,base,cases)
        score.update(windows=detail,parameters=params)
        output[variant] = score
    return dict(schema='eth06-page90-v1',source_sha256=digest(raw),physical=False,
        scope='364 simultaneous after revision only. Compare every RT pair with rearm on and separate 000/000 control. Frontier restricted to 16 RT.',
        fragment_B=FRAG,assumptions_ns=dict(new_order3=ALLOC,new_order0=555,last_release=FREE),
        debit='1220 per 17 refill attempts and 90 per 17 RX frames, floor with carry. Common to all modes.',
        columns=['id','total_refills','new_blocks','min_free','max_free','min_peak_blocks','max_peak_blocks'],
        parameters='Order, initial consumed slots before 256 ring allocations, late flag. Late = release RX data at modeled consumption, ACK still in poll. All references logical.',
        comparison='Delta vs 000/000 per scenario. Changes and absolute service delta shifts measured against smooth 89. CPU ns summed, lower is better. Service = peer, port p95 and gaps.',
        limits='Hypothetical timing only. Continuous fallback omits cost of failed order-3 allocations. No real OOM, user traffic, cache coherency or allocator contention measured.',
        profiles=output)


if __name__=='__main__':
    import sys
    grid,source,out = map(Path,sys.argv[1:])
    before,after,_ = read_grid(grid)
    for name,value in [('prices',prices(before,after)),('pages',pages(after,source))]:
        with (out/(name+'.json')).open('xb') as f:
            f.write(pack(value))
        print(name,digest(pack(value)))
