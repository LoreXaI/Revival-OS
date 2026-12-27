# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched virtual ablations. The historical F5 model and scoring are read-only."""
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import median

from . import f6_factor as sim
from .f5_84.freeze import pack
from .sustained import require

PIN = '6b2337feaba282e9485bcd13545b6ac02ce00711f5d22ddf6cfd023c680331e8'
AXES = ('N0','R0','T0','N1','R1','T1')
FIELDS = ('busy','peer95','peer_max','end','p95_0','gap_0','p95_1','gap_1')
OFF, ON = '000/000','111/111'


def paired(path, jobs):
    # Reuse the published post-85 grid. The first exploratory run is a
    # smaller design and has already seen 85. It cannot be the old control.
    raw = (path/'cells.json').read_bytes()
    require(sha256(raw).hexdigest()==PIN,'matrix drift')
    new = json.loads(raw)
    require([b['case'] for b in new]==json.loads(pack(list(sim.scenarios()))),'design drift')
    require(all(b['matched'] for b in new),'missing cell')
    old = {}
    tasks = []
    for case in sim.scenarios():
        if not all(case[0]):
            continue
        require(sim.f5.BASE.ack_every==2 and sim.f5.BASE.skb_segments==8,'F5 defaults')
        tasks.append(case[:-2]+(8,False))
    from multiprocessing import get_context
    with get_context('spawn').Pool(jobs) as pool:
        for b in pool.imap(evaluate_old,dict.fromkeys(tasks),chunksize=1):
            old[b['case']] = b
    after = [b for b in new if all(b['case'][0])]
    before = [old[key] for key in tasks]
    require(len(before)==len(after)==364,'pair count')
    return before,after


def evaluate_old(case):
    return sim.evaluate(case)


# Bits ordered NAPI, RX and TX per interface, from the left in the printed mask.
BITS = [1<<i for i in reversed(range(6))]
GROUPS = BITS+[36,18,9]
NAMES = AXES+('N_both','R_both','T_both')
PAIRS = list(combinations(range(6),2))
KEYS = [format(i//8,'03b')+'/'+format(i%8,'03b') for i in range(64)]


def effects(y):
    """Integer ns. Positive ablation means keeping the option costs time."""
    require(len(y)==64,'incomplete cube')
    # Anchored expansion at 000/000. Sum of all coefficients exactly reconstructs ON.
    coef = list(y)
    for bit in BITS:
        for i in range(64):
            if i & bit:
                coef[i] -= coef[i^bit]
    phi60 = [sum(coef[i]*(60//i.bit_count()) for i in range(1,64) if i & b) for b in BITS]
    gap = y[63]-y[0]
    require(sum(phi60)==60*gap,'Shapley residual')
    gains = [y[63]-y[63^b] for b in GROUPS]
    # Balanced mean effects scaled by 32, pairs scaled by 16. Grouped
    # toggles hold one common setting on both ports, leaving four free bits.
    means32 = [sum(y[i|b]-y[i] for i in range(64) if not i&b)
               * (1 if b.bit_count()==1 else 2) for b in GROUPS]
    pairs16 = []
    for j,k in PAIRS:
        a,b = BITS[j],BITS[k]
        pairs16.append(sum(y[i|a|b]-y[i|b]-y[i|a]+y[i] for i in range(64) if not i&(a|b)))
    high = sum(v for i,v in enumerate(coef) if i.bit_count()>=3)
    return gap,gains,means32,pairs16,phi60,high


def outcome(block):
    rows = block['rows']
    ref = rows[OFF]['cost']
    def status(row):
        if row['cost']==ref:
            return 'tie'
        return 'worse' if any(a>b for a,b in zip(row['cost'],ref,strict=True)) else 'better'
    return {k:status(v) for k,v in rows.items()}


def groups(block):
    flows,rate,phase,price,initial,missed,hold,width,compressed = block['case']
    return [f'{s}-{d}' for s,d in flows]+[rate,phase,price,initial,int(missed),hold,width,int(compressed)]


def classify(blocks):
    labels = [outcome(b) for b in blocks]
    rows = {}
    for key in KEYS:
        counts = Counter(r[key] for r in labels)
        rows[key] = dict(better=counts['better'],worse=counts['worse'],tie=counts['tie'],
                         frontier=sum(key in b['front'] for b in blocks))
    return rows,labels


def aggregate(values):
    return dict(n=len(values),negative=sum(x<0 for x in values),positive=sum(x>0 for x in values),
                minimum=min(values),maximum=max(values),median=median(values),
                mean=round(sum(values)/len(values),4))


def analyze(before,after,folder):
    require(len(before)==len(after)==364,'matched cases')
    axes = ['ge0','ge1','MiB_s_each','phase_half','price','initial','missed','hold_ns',
            'width','compressed']
    allstats = {}
    summaries = {}
    transitions = Counter()
    dimensions = ['all','worse_here','same_103']
    labels = {}
    for name,batch in (('before',before),('after',after)):
        require(all(b['matched'] and len(b['rows'])==64 and all(v['ok'] for v in b['rows'].values())
                    for b in batch),'invalid block')
        rankings,labels[name] = classify(batch)
        summaries[name] = dict(rank=rankings,sha256=sha256(pack(batch)).hexdigest(),
                               distinct=len(set(pack(b['case']) for b in batch)))
    selected = [x[ON]=='worse' for x in labels['after']]
    require(sum(selected)==103,'drift')
    for b,a in zip(before,after,strict=True):
        require(pack(b['case'][:-2])==pack(a['case'][:-2]) and
                list(b['case'][-2:])==[8,False],'unpaired')
    for i in range(len(selected)):
        transitions[labels['before'][i][ON]+'-to-'+labels['after'][i][ON]] += 1
    for name,batch in (('before',before),('after',after)):
        from collections import defaultdict
        values = {d:defaultdict(list) for d in dimensions}
        failures = Counter()
        pair_names = [AXES[j]+'*'+AXES[k] for j,k in PAIRS]
        with (folder/(name+'.csv')).open('x',newline='') as f:
            w = csv.writer(f,lineterminator='\n')
            w.writerow(['id',*axes,'in_103','metric','base_ns','full_ns','delta_ns',
                        *['keep_'+n for n in NAMES],*['phi60_'+n for n in AXES],
                        *['pair16_'+n for n in pair_names],'anchored_order_ge3_ns'])
            for i,block in enumerate(batch):
                reject = labels[name][i][ON]=='worse'
                for j,metric in enumerate(FIELDS):
                    y = [block['rows'][k]['cost'][j] for k in KEYS]
                    gap,keep,means,pairs,phi,high = effects(y)
                    if gap>0:
                        failures[metric]+=1
                    w.writerow([i+1,*groups(block),int(selected[i]),metric,y[0],y[-1],gap,
                                *keep,*phi,*pairs,high])
                    series = {'delta':gap}
                    for n,t,m in zip(NAMES,keep,means,strict=True):
                        series['keep_'+n] = t
                        series['avg_'+n] = m/32
                    series.update({n:v/16 for n,v in zip(pair_names,pairs,strict=True)})
                    for enabled,group in zip((True,reject,selected[i]),dimensions,strict=True):
                        if enabled:
                            for key,value in series.items():
                                values[group][metric+' '+key].append(value)
        summaries[name]['failure_counts'] = failures
        allstats[name] = {d:{k:aggregate(v) for k,v in table.items()} for d,table in values.items()}
        require(all(v['n']==103 for v in allstats[name]['same_103'].values()),'selected denominator')
        with (folder/(name+'-losses.csv')).open('x',newline='') as f:
            w = csv.writer(f,lineterminator='\n')
            w.writerow(['id',*axes,'in_103','regressions_ns','helps_existing','safe_after_removal',
                        'cpu_delta_ns','peer_max_delta_ns','all_interactions_ns'])
            for i,block in enumerate(batch):
                if labels[name][i][ON]!='worse':
                    continue
                rows = block['rows']
                cost = lambda k: rows[KEYS[k]]['cost']
                diff = [v-b for v,b in zip(cost(63),cost(0),strict=True)]
                bad = [j for j,v in enumerate(diff) if v>0]
                helps = [n for n,b in zip(NAMES,GROUPS) if any(cost(63^b)[j]<cost(63)[j] for j in bad)]
                safe = [n for n,b in zip(NAMES,GROUPS) if labels[name][i][KEYS[63^b]]!='worse']
                net = [cost(63)[j]-sum(cost(b)[j] for b in BITS)+5*cost(0)[j] for j in bad]
                w.writerow([i+1,*groups(block),int(selected[i]),
                            ' '.join(f'{FIELDS[j]}={diff[j]}' for j in bad),' '.join(helps),' '.join(safe),
                            diff[0],diff[2],' '.join(map(str,net))])
    for name,stats in [('ablation',allstats),('comparison',dict(summary=summaries,changes=transitions))]:
        with (folder/(name+'.json')).open('xb') as f:
            f.write(pack(stats))


if __name__=='__main__':
    import sys
    path = Path(sys.argv[1])
    before, after = paired(path,int(sys.argv[2]))
    analyze(before,after,path)
