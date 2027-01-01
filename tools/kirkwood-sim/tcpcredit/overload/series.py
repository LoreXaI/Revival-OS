# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed scenarios, original objective and separate overload guard."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from statistics import median
import json
from ..model.learning import compare, costs
from .driver import run, FRAME, T0, MS, check
from .recovery import Load

PHASES = [0,193,400,800,1200,1600]
BLIND = [71,617,1379,2671]
METRICS = ['drops','horizon_ns','rx_ns','rx_p99_ns','sensitive_p99_ns','sensitive_max_ns']
POLICIES = ['ref','ideal','gate']
ARM = {'ideal':1,'gate':2}
PRICES = costs()[0]
ORIGINAL = 'c39adb09c744035b6bf54df97e9c7c5a766398ec1014cc39eb854b17e68e66cb'


def grid():
    for delay in [20,5,1,'rack','uncut']:
        for duration in [0,650,1200,1400,1500,1600,1800,2000]:
            yield delay,Load('b'+str(duration), block_us=duration)
        for period in (4000,12000,40000):
            yield delay,Load('p'+str(period),block_us=1800,period_us=period)


def reserve():
    for case, values in [
        ('nominal',{}),('dual',dict(flows=2)),('four',dict(flows=4)),
        ('near',dict(delay_us=40)),('far',dict(delay_us=420)),
        ('small',dict(capacity_kib=128)),('large',dict(capacity_kib=1024)),
        ('full',dict(full=True)),('busy',dict(read_extra=6000))]:
        yield Load(case,block_us=1750,period_us=7000,**values)
    yield Load('combined',flows=2,delay_us=280,capacity_kib=256,read_extra=4000,
               block_us=1900,period_us=11000)
    yield Load('quiet',flows=2,slow=7500)


def controls():
    return [Load('one_hole',holes=1),Load('group',holes=4),
            Load('reorder_short',reorder_slots=2),Load('reorder_long',reorder_slots=50),
            Load('one_tail',tail=1),Load('tail',tail=2),Load('probe_lost',tail=2,lose_probe=True),
            Load('late_ack',tail_ack_us=35000),Load('mem_ack',ack_hold_us=12000),
            Load('credit_ack',ack_hold_us=35000),Load('reader',pause_ms=35)]


def score(a,b):
    delta=[b[k]-a[k] for k in METRICS]
    safe = delta[0]<=0 and max(delta[1:])<=2*FRAME
    return dict(pareto=max(delta)<=0 and min(delta)<0,
                win=safe and delta[0]<0 and min(delta[1],delta[3]) < -2*FRAME,
                veto=not safe,delta=delta)


def divergence(a,b):
    for x,y in zip(a,b):
        if x!=y:
            return min(x[0],y[0])
    if len(a)!=len(b):
        return (a if len(a)>len(b) else b)[min(len(a),len(b))][0]


def trial(case,delay):
    bundle={}
    ref=[]
    for policy in POLICIES:
        wire=[]
        r=run(case,policy,PRICES,delay,wire)
        if policy=='ref':
            ref=wire
        else:
            r['diverge_ns']=divergence(ref,wire)
            r['decision_ns']=(T0 + (case.phase_us*1000 if case.at_pulse else 0)
                              if policy=='ideal' else r['gate_ns'])
            if r['diverge_ns'] is not None:
                events=[f[k] for f in r['times'] for k in ('accepted','withheld') if k in f]
                check(events and min(events)<=r['diverge_ns'],f'unexplained divergence {case}/{delay}')
            check(r['pre']==bundle['ref']['pre'] or policy=='ideal','gate leaked future')
            r['guard']=score(bundle['ref'],r)
        bundle[policy]=r
    return bundle


def group(c,delay,phases):
    return [trial(replace(c,phase_us=p),delay) for p in phases]


def historical(first,folder):
    raw=(folder/'learning.json').read_bytes()
    check(sha256(raw).hexdigest()==ORIGINAL,'learning pin')
    idx=json.loads(raw)
    rx=(folder/'rx_shared.json').read_bytes()
    check(sha256(rx).hexdigest()==idx['traces']['rx_shared.json'],'rx pin')
    row=json.loads(rx)['overload']
    for name,i in [('ref',0),('ideal',2)]:
        for new,old in zip(first[:2],row['arms'][i],strict=True):
            check(all(new[name][k]==old[k] for k in METRICS+['cpu_ns']), 'historical mismatch')
    score0=compare([x['ref'] for x in first[:2]],[x['ideal'] for x in first[:2]])
    check(row['scores'][2]==score0==0,'original verdict')
    return dict(score=score0,learning=ORIGINAL,rx=sha256(rx).hexdigest())


def attachment(groups):
    text='repair_ms block_us delta_total_pct delta_rx_p99_pct delta_sensitive_p99_pct drops_REF drops_C2_128\n'
    for delay,b in [(20,1200),(20,1600),(20,1800),(20,2000),(5,1800),(1,1800)]:
        rows=[]
        for r in groups[f'{delay}/b{b}']:
            a,z=r['ref'],r['ideal']
            rows.append([(z[k]/a[k]-1)*100 for k in ('horizon_ns','rx_p99_ns','sensitive_p99_ns')]+
                        [a['drops'],z['drops']])
        text+=f'{delay} {b} '+str([[round(x,2) for x in (min(v),median(v),max(v))]
                                   for v in zip(*rows)])+'\n'
    return text


def summary(rows):
    out={}
    for policy in ARM:
        votes=[r[policy]['guard'] for r in rows]
        out[policy]=dict(
            **{k:sum(v[k] for v in votes) for k in ('win','veto','pareto')},
            median_delta=[median(v) for v in zip(*(s['delta'] for s in votes))],
            first_drop_before_ack=sum(r[policy]['loss_ns'] is not None and
                all(r[policy]['loss_ns']<f.get('accepted',10**12) for f in r[policy]['times']) for r in rows))
    return out


def save(path,data):
    raw=(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    path.write_bytes(raw)
    return sha256(raw).hexdigest()
