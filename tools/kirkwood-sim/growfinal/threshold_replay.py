# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay measured grant runs against the paired ALIGN service clocks."""
from pathlib import Path
import json
import sys
import math

from .threshold_data import MODES, CASES, complete
from .model import scale, design, require
from align01.engine import IX

SIZE = 264*256
METRICS = 'MiB_s cpu_ms_MiB storage_ops tail_KiB p99_ms max_ms spent_wait_ms'.split()


def plan(starts, extent, residue):
    """4 KiB pages. End a native run at each new measured grant start."""
    p = 0
    schedule = []
    for idx, count in [*starts, (extent,0)]:
        require(p<=idx<=extent,'overlap')
        while p<idx:
            n=min(32,idx-p)
            schedule.append((max(0,p-32),p,n))
            p+=n
        for j in range(count):
            n=min(128,extent-p)
            require(n>0,'empty grant')
            schedule.append((p-(residue if j else 32),p,n))
            p+=n
    require(all(b[0]>=a[0] for a,b in zip(schedule,schedule[1:])),'marker order')
    return schedule


def measured(obs,d):
    runs=obs['runs']
    # The first decision of every episode follows a native 32-page tail.
    starts=[(r['first']+32,r['grants']) for r in runs]
    require(sum(c for _,c in starts)==len(d['grants']),'grants')
    bands=[d[k] for k in ('before117','from117')]
    sectors=sum(sum(b['sectors']) for b in bands)
    require(sectors%8==0 and sectors>=SIZE*8 and all(not b['repeat'] for b in bands),'coverage')
    return starts,sectors//8,d['member_ios']


def replay(trace,tail,design_row,hot=frozenset()):
    # ALIGN grid.c dependencies at page resolution, wire/ACK clocks at 64 KiB.
    starts,extent,ios=trace
    sched=plan(starts,extent,tail)
    ios=ios if ios is not None else len(sched)
    a,(base,us,duty,serial)=design_row
    size=a[IX['size']]*16
    require(not serial and size in (SIZE,5120),'calendar')
    rpc,depth,workers,credit,ack,think,wire,media,setup=[a[IX[k]] for k in
        ('rpc','depth','workers','credit','ack','think','wire','media','setup')]
    cost=base+ios*us/(size/256*1000)
    wire=max(wire,math.ceil(62500*cost/duty))
    batches=len(sched) if not hot else sum(any(p+j not in hot for j in range(n)) for _,p,n in sched)
    host=[0]*workers
    done=[0]*extent
    insert=[0]*extent
    acks=[]
    release=[]
    times=[]
    queue=line=storage=wait=job=0
    for op,i in enumerate(range(0,size,rpc*16)):
        w=host.index(min(host))
        start=max(host[w],0 if op<depth else release[op-depth]+think)
        ready=start
        end=i+rpc*16
        while job<len(sched) and sched[job][0]<end:
            marker,p,n=sched[job]
            require(i<=marker<=p,'arrival')
            if marker>i:
                ready=max(ready,max(done[i:marker]))
            if marker<p:
                ready=max(ready,insert[marker])
            # Spread the observed member operations over logical batches.
            # Fold OS/firmware overhead into setup exactly once.
            length=n if not hot else sum(p+j not in hot for j in range(n))
            if length:
                service=length*media/16+setup*ios/batches
                storage=max(storage,ready)+service+(0 if p else 10000000)
                done[p:p+n]=[storage]*n if not hot else [0 if p+j in hot else storage for j in range(n)]
                insert[p:p+n]=[ready]*n
            job+=1
        require(all(done[j]>0 or j in hot for j in range(i,end)),'demand hole')
        ready=max(ready,max(done[i:end]))
        wait+=ready-start
        queue=max(ready,queue)
        for j in range(i//16,end//16):
            if j>=credit:
                queue=max(queue,acks[j-credit])
            line=max(line,queue)+wire
            acks.append(line+ack)
            if (j+1)%16==0:
                times.append(line)
        host[w]=queue
        release.append(line)
    require(all(i>=size and p>=size for i,p,n in sched[job:]),'tail')
    gaps=sorted((b-a)/1e6 for a,b in zip(times,times[1:]))
    return [size/256*1e9/line,cost,ios,(extent-size)*4,gaps[-1-len(gaps)//100],gaps[-1],wait/1e6]


def ideal(mode,tail):
    first=256*(16 if mode=='G512' else int(mode[1:]))+64
    count=(SIZE-first+tail+127)//128
    return [(first,count)],first+count*128,None


def profile(data,rows,k,rpc,depth,setup,scales):
    config=design(scales,rpc,depth,2,0,16,200,setup=setup)
    def evaluate(m):
        v=rows[m]['use']['rows'][k]
        trace=measured(data['observed'][m][k],v)
        return [replay(trace,t,config) for t in (32,64)]
    values={m:evaluate(m) for m in MODES}
    g,e=values['G512']
    m16,ref=values['M16']
    result={}
    for m,(c,d) in values.items():
        tail=32 if m=='G512' else 64
        y=g if m=='G512' else d
        direct=e[0]-g[0]
        availability=c[0]-g[0]
        interaction=(d[0]-c[0])-direct
        require(abs(direct+availability+interaction-(d[0]-g[0]))<1e-8,'interaction')
        result[m]=dict(observed_schedule=y,ideal=replay(ideal(m,tail),tail,config),
                       vs_G512=[a-b for a,b in zip(y,g,strict=True)],
                       vs_M16=[a-b for a,b in zip(y,ref,strict=True)],
                       fixed_schedule_128_256=[c[0],d[0]],
                       threshold_only_interaction=None if m=='G512' else
                       [c[0]-m16[0],(d[0]-c[0])-(ref[0]-m16[0]),d[0]-ref[0]],
                       effects=None if m=='G512' else [direct,availability,interaction,d[0]-g[0]])
    return result


def guest(d,r):
    a,b=d['before117'],d['from117']
    first=[sum(x['first'][i][j] for x in (a,b) for i in range(3)) for j in range(3)]
    bios=[a['jobs'][i]+b['jobs'][i] for i in range(2)]
    sec=[a['sectors'][i]+b['sectors'][i] for i in range(2)]
    wide_seen=sum(sum(x['first'][2]) for x in (a,b))
    # Bound useful data per source. Absent pages and missing first samples can come from either path.
    unknown=SIZE-sum(first)
    require(0<=unknown and wide_seen*8<=sec[1] and sum(sec)>=SIZE*8,'attribution')
    wait=sum(sum(x['ns']) for x in (a,b))/1e6
    runs=r['runs']
    spans=[v['reentry_pages']/256 for v in runs if 'reentry_pages' in v]
    t=d['counts']
    return dict(member_ios=d['member_ios'],member_KiB=(t[3]+t[6])/2/d['member_ios'],
                rd0=[t[1],t[3]],rd1=[t[4],t[6]],bios=bios,bio_KiB=sum(sec)/2/sum(bios),
                wide_pct=100*sec[1]/sum(sec),sectors=sec,tail_KiB=d['extra_KiB'],
                first=first,unknown=unknown,wide_first_pages=wide_seen,lock_ms=wait,
                useful_wide_pct_bounds=[100*max(wide_seen,SIZE-sec[0]//8)/SIZE,
                                        100*min(wide_seen+unknown+first[2],sec[1]//8)/SIZE],losses=len(spans)+int('loss' in runs[-1]),
                discarded_steps=r['lost_steps'],recovery_MiB=spans,
                censored_MiB=runs[-1].get('censored_pages',0)/256,
                grants=len(d['grants']),episodes=len(runs),longest_MiB=max(v['grants'] for v in runs)/2,
                cpu_ms_MiB=t[0]*10/264,vm=t[7:],MiB_s=264e9/d['ns'],rpc=d['rpc'][0],
                gap99_ms=sorted(d['gap_ns'][1:])[-3]/1e6)


def resident(rows,scales):
    # Alternate hot bands are known before the first byte (mincore fixture).
    # Run an identical delivery envelope for each, without claiming an NFS measurement.
    results={}
    for stride in (0,32,128):
        hot={i for i in range(4352,5120) if stride and not ((i-4352)//stride)%2}
        require(len(hot)==(384 if stride else 0),'residency')
        for m in MODES:
            d=rows[m]['brief']['rows'][f'cache {stride}']
            g=d['grants']
            tail=32 if m=='G512' else 64
            start=g[0]+32
            require(g[1:]==[start+128*j-tail for j in range(1,len(g))],'single burst')
            extent=5120+len(hot)+int(d['extra_KiB']/4)
            trace=([(start,len(g))],extent,d['member_ios'])
            results[f'{m}/{stride}']=replay(trace,tail,design(scales,2,2,2,0,16,200,size=20),hot)
    return results


def report(data):
    scales=scale()
    rows=complete(data)
    raw={k:{m:guest(rows[m]['use']['rows'][k],data['observed'][m][k])
            for m in MODES} for k in CASES}
    studies={}
    for k in CASES:
        rpc=int(k.split()[1])//64
        for depth,setup in ((1,50),(2,50),(4,50),(2,350)):
            studies[f'{k}/{depth}/{setup}']=profile(data,rows,k,rpc,depth,setup,scales)
    def slim(z):
        if isinstance(z,float):
            return round(z,5)
        if isinstance(z,dict):
            return {k:slim(v) for k,v in z.items()}
        if isinstance(z,list):
            return list(map(slim,z))
        return z
    return slim(dict(columns=METRICS,guest=raw,clock=studies,resident=resident(rows,scales),media_MiBs=scales['scale'],
                     threshold_columns_MiBs=['availability_change_at_128','interaction_change','delta_vs_M16'],
                     effect_MiBs=['renewal_only_on_G512','availability_at_128','interaction','total']))


if __name__=='__main__':
    print(json.dumps(report(json.loads(Path(sys.argv[1]).read_text())),sort_keys=True,indent=1))
