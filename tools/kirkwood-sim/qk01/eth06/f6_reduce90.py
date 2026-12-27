# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce historical 89 cells and only the extra, stateful sequences for 90."""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import json

from . import f6_dynamic90 as dyn, f6_tails90, f6_oracle90
from .f5_84.freeze import pack, digest
from .sustained import require

EPISODES = 'de455d16b648a5ff8cc36bce8bd508d050e0264f1b0ffe39f8b6a27de439772e'
BASE = '111/111'
REARM = '100/100'
SERVICE = (1,2,4,5,6,7)


def probe(runs):
    c = Counter()
    for r in runs:
        c.update(r[BASE]['events'])
    out = {}
    for kind in ('rx','tx'):
        n = c[kind+'_blocks']
        events = c[kind+'_events']
        estimates = {}
        for signal in dyn.SIGNALS:
            prefix = signal+'_'+kind+'_'
            tp,fp = c[prefix+'tp'],c[prefix+'fp']
            estimates[signal] = dict(tp=tp,fp=fp,fn=events-tp,tn=n-events-fp,
                mae_heads=c[prefix+'abs']/n,wrong_depth=c[prefix+'wrong'],
                precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/events if events else None)
        if kind=='rx':
            tp = c['empty_bulk']
            fp = c['empty']-tp
            estimates['empty_only'] = dict(tp=tp,fp=fp,fn=events-tp,tn=n-events-fp,
                precision=tp/c['empty'] if c['empty'] else None,recall=tp/events if events else None)
        out[kind] = dict(blocks=n,positive_blocks=events,signals=estimates)
    return out


def cpu(row):
    return sum(v[0] for v in row['cost'])


def contrast(rows, control):
    require(len(rows)==len(control) and rows,'matching')
    v = [x[0]-y[0] for row,ref in zip(rows,control,strict=True)
         for x,y in zip(row['cost'],ref['cost'],strict=True)]
    service = [max(x[i]-y[i] for i in SERVICE) for row,ref in zip(rows,control,strict=True)
               for x,y in zip(row['cost'],ref['cost'],strict=True)]
    return dict(windows=len(v),cpu_delta_ns=sum(v),mean_ns=sum(v)/len(v),
                percent=100*sum(v)/sum(map(cpu,control)),max_cpu_cost_ns=max(v),
                lower_cpu=sum(d<0 for d in v),lower_no_service_loss=sum(
                    d<0 and t<=0 for d,t in zip(v,service,strict=True)),
                service_regressions=sum(t>0 for t in service),
                service_ge_1us=sum(t>=1000 for t in service),
                service_ge_10us=sum(t>=10000 for t in service),
                max_service_delta_ns=max(service),
                depleted_step_mean_ns=sum(v[2::4])/len(rows))


def group(row, axis):
    if axis=='price':
        return row['price']
    return '+'.join(sorted({name.rsplit('-',1)[0] for name in row['family']}))


def cv(runs,axis):
    """Select a complete threshold rule on training only. No price as feature."""
    names = sorted({group(r[BASE],axis) for r in runs})
    def choose(training,keys):
        return min(keys,key=lambda k:sum(cpu(r[k]) for r in training))
    folds = {}
    for name in names:
        train = [r for r in runs if group(r[BASE],axis)!=name]
        test = [r for r in runs if group(r[BASE],axis)==name]
        a,b = choose(train,dyn.RULES),choose(train,dyn.STATIC)
        both = choose(train,dyn.STATIC+dyn.RULES)
        folds[name] = dict(selected_rule=a,selected_static=b,selected_either=both,
            held_out=contrast([r[a] for r in test],[r[b] for r in test]))
    return folds


def study(rows):
    by_key = defaultdict(dict)
    for row in rows:
        k = tuple(row['family']),row['price']
        pair = row['policy'],row['toll']
        require(pair not in by_key[k] and len(row['cost'])==4,'sequence')
        by_key[k][pair] = row
    require(len(by_key)==70,'split')
    out = {}
    for toll in dyn.TOLLS:
        runs = [{k:table[k,0 if k in dyn.STATIC else toll] for k in dyn.STATIC+dyn.RULES}
                for table in by_key.values()]
        report = {}
        for policy in dyn.STATIC+dyn.RULES:
            batch = [r[policy] for r in runs]
            report[policy] = dict(decisions=sum(b['events'].get('decisions',0) for b in batch),
                switches=sum(b['events'].get('switches',0) for b in batch),
                vs_full=contrast(batch,[r[BASE] for r in runs]),
                vs_rearm=contrast(batch,[r[REARM] for r in runs]),
                price={p:contrast([r[policy] for r in runs if r[BASE]['price']==p],
                                  [r[BASE] for r in runs if r[BASE]['price']==p])
                       for p in dyn.sim.PRICES})
        out[str(toll)] = dict(policies=report,family=cv(runs,'family'),price=cv(runs,'price'))
    return dict(prediction=probe(runs),tolls=out)


def dynamic(source):
    raw = source.read_bytes()
    require(digest(raw)==EPISODES,'unverified sequence')
    rows = json.loads(raw)
    require(len(rows)==3360,'count')
    return dict(schema='eth06-dynamic90-v1',physical=False,source_sha256=EPISODES,
        units='ns. Positive = higher cost. Windows = correlated sequence steps, not replicas.',
        dose='14 oriented service pairs x 5 prices x 4 steps per revision and arm, 512 KiB per active port.',
        steps='2 aligned, 32 aligned, swap and empty stock 32 offset, swapped 2 offset, MiB/s each.',
        state='Drain queues at each step. Carry occupancy, counter proxies and policy. Empty stock before step 3 is hidden from estimates. No OOM injection in timed sequences.',
        prediction='111/111. RX predicts at least one fill if depth < demand. TX flags risk if depth + 16 >= 64 before reclaim. Positive label is an actual bulk or drain in the model.',
        policy='Local or shared proxy, simulated occupancy or hysteresis (+8 heads margin to enable). Batch enables TX and RX from 5 requests, batch_stock also RX on sufficient stock. Static NAPI 1 on both ports. Charge ns once per decision including updates.',
        selection='Minimize sum of busy ns on train. Exclude both directions/orderings of entire protocol pair or all sequences at one price. No coefficient or protocol in the hot path.',
        **{rev:study([row for row in rows if row['revision']==rev]) for rev in ('before','after')})


def table(tails, target):
    """Readable magnitudes by sign, conditional on change, in microseconds."""
    with target.open('x',newline='') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['mode','reference','revision','metric','sign','n','ties',
                         'median_us','p95_us','max_us','max_id','reversals'])
        for mode,refs in tails['contrasts'].items():
            for control,comparison in refs.items():
                for revision in ('before','after'):
                    for name,stats in comparison[revision]['metrics'].items():
                        flips = comparison['sensitivity']['metrics'][name]['reversal_ids']
                        for sign in ('gain','loss'):
                            d = stats[sign]
                            ns = d['ns']
                            mag = [ns[k]/1000 for k in ('median','p95','maximum')] if ns else [None]*3
                            writer.writerow([mode,control,revision,name,sign,d['n'],stats['tie'],
                                             *mag,ns and ns['first_max_id'],len(flips)])


def reduce(origin,episodes,out):
    old,new,solo = dyn.read_grid(origin)
    tails = f6_tails90.reduce(old,new)
    table(tails,out/'magnitudes.csv')
    for name,data in [('tails',tails),
                      ('static',f6_oracle90.reduce(old,new,solo)),
                      ('dynamic',dynamic(episodes))]:
        raw = pack(data)
        with (out/(name+'.json')).open('xb') as f:
            f.write(raw)
        print(name,digest(raw))


if __name__=='__main__':
    import sys
    reduce(*(Path(x) for x in sys.argv[1:]))
