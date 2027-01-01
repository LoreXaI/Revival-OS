# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed comparisons for 03. Export raw records outside the worktree."""
from dataclasses import replace
from math import ceil
from pathlib import Path
import sys
from .driver import run
from .lab import Case
from ..overload.series import PRICES, METRICS, score, divergence, check, save
from ..overload.driver import run as historical
from ..model.learning import compare
from ..model.loop import FRAME, T0

PHASES=(0,193,1600)
LEADS=(8000,*range(4000,-3001,-250))
FIELDS=METRICS+['rx_first_ns','rx_max_ns','query_first_ns','query_end_ns']
MODES=('stopped','partial','normal')


def judge(a,b):
    d={k:b[k]-a[k] for k in FIELDS}
    worst=max(v-u for x,y in zip(a['per_reader_ns'],b['per_reader_ns'],strict=True)
              for u,v in zip(x,y,strict=True))
    safe=d.pop('drops')<=0 and max(worst,max(d.values()))<=2*FRAME
    good=min(d[k] for k in ('sensitive_max_ns','sensitive_p99_ns','rx_p99_ns','rx_max_ns')) < -2*FRAME
    bg=b['background']
    return dict(win=bool(safe and good and bg and bg['fair']),veto=not safe or bool(bg and not bg['fair']))


def record(c,mode,recovery,wire):
    r=run(c,mode,PRICES,recovery,wire)
    if c.service=='stopped' and c.action=='now' and mode!='timed':
        old=historical(c,mode,PRICES,recovery,[])
        check(all(old[k]==r[k] for k in old),'02B drift')
    release=T0+c.phase_us*1000
    signal=dict(ideal=T0,gate=r['gate_ns'],timed=release-c.lead_us*1000).get(mode)
    link=(ceil(c.delay_us*1000/FRAME)+1)*FRAME
    r.update(signal_ns=signal,transit_ns=link,
             flying=sum(t<signal<=t+link for t,*_ in wire) if signal is not None else None,
             first=sum(v for epoch,_,v in r['bursts'] if epoch==0))
    r['later']=r['drops']-r['first']
    return r


def pair(c,recovery='rack',grid=False,local=False):
    wire=[]
    ref=record(c,'ref',recovery,wire)
    rows={'ref':ref}
    def add(key,params,policy='ref'):
        packets=[]
        r=record(params,policy,recovery,packets)
        sent=divergence(wire,packets)
        r.update(protection=score(ref,r),service=judge(ref,r),
                 send_ns=sent,arrival_ns=None if sent is None else sent+r['transit_ns'])
        if sent is not None and policy!='ref':
            check(min((m[k] for m in r['times'] for k in ('accepted','withheld') if k in m),
                      default=10**12)<=sent,'unexplained sender change')
        rows[key]=r
    if not local:
        add('gate',c,'gate')
        add('ideal',c,'ideal')
        leads=LEADS if grid else [0]
        if grid and c.ack_hold_us:
            leads=(*leads,*range(-4000,-18001,-1000))
        for us in leads:
            add(str(us),replace(c,lead_us=us),'timed')
    if recovery=='rack':
        for mode in ('defer','always','split'):
            for cost in (0,5):
                add(mode+str(cost),replace(c,action=mode,overhead_us=cost))
    return rows


def doses(stage):
    base=Case('load',block_us=1800)
    if stage=='lead':
        for label,hold,gap in [('plain',0,0),('held',12000,0),('spaced',12000,4)]:
            for p in PHASES:
                c=replace(base,phase_us=p,ack_hold_us=hold,gap_slots=gap)
                yield f'{label}/{p}',pair(c,grid=True)
    elif stage=='work':
        for p in PHASES:
            for service in MODES[1:]:
                yield f'{service}/{p}',pair(replace(base,phase_us=p,service=service))
            for delay in (1,5,20):
                yield f'{delay}/{p}',pair(replace(base,phase_us=p),delay)
            for duration in (1800,10000,20000):
                r=record(replace(base,phase_us=p,block_us=duration,service='pause'),'ref','rack',[])
                yield f'pause{duration}/{p}',{'ref':r}
            for duration in (1800,10000):
                for stall in (900,1800):
                    c=replace(base,phase_us=p,block_us=duration,service='pause',stall_us=stall)
                    yield f'pause{duration}-{stall}/{p}',{'ref':record(c,'ref','rack',[])}
            yield f'quiet/{p}',pair(replace(base,phase_us=p,block_us=0,service='normal'))
    elif stage=='reserve':
        for w,period in [(1350,6000),(2100,11000)]:
            for f in (1,2):
                for p in (313,981,2053):
                    c=replace(base,phase_us=p,service='normal',block_us=w,period_us=period,
                              flows=f,read_extra=(f-1)*3000)
                    yield f'{w}-{f}/{p}',pair(c,local=True)
    else:
        raise ValueError(stage)


def ordinary(data):
    out={}
    for name in sorted({k.split('/')[0] for k in data if k.endswith('/0')}):
        rows=[data[f'{name}/{p}'] for p in PHASES[:2]]
        out[name]={k:compare([r['ref'] for r in rows],[r[k] for r in rows])
                   for k in rows[0] if k!='ref'}
    return out


if __name__=='__main__':
    prog,stage,dest=sys.argv
    path=Path(dest)
    path.mkdir()
    data=dict(doses(stage))
    print(stage,sum(len(x) for x in data.values()),save(path/'runs.json',data))
    print(save(path/'ordinary.json',ordinary(data)))
