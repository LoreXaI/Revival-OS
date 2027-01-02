# SPDX-License-Identifier: GPL-3.0-or-later
"""ALIGN-01. Read-only sensitivity on shared CPU, two files and a mirror."""
from functools import partial
import json
from pathlib import Path

from pipeline01.concurrency import run
from pipeline01.replay import source,REF,DIR,INPUTS
from pipeline01.services import PIN
from read04.first import require,sha
from read04.front import START,END,M,grants
from read04.measured import ROOT,load
from read04.share import tx
from sched00.replay import opt02

# Values are KiB, not socket knobs. B is unmodified GROW512.
PLANS = dict(B=(512,0),D=(512,128),W=(256,0),N=(128,0))
SCENARIOS = dict(
    parallel={}, skew=dict(delay_us=12000), shared=dict(same=True),
    slow_second=dict(peer=40), slow_first=dict(speed=40),
    busy=dict(cpu=(8,8),interrupt_us=1000,bus=256),
    serial_cpu=dict(wait_cpu=True), pressure=dict(pressure=96,retire_queue=True),
    streaming=dict(sizes=(264,32),pace=(0,8)),
    small=dict(sizes=(264,1),delay_us=500000))
COLUMNS = 'both rates first_ms p99_ms max_ms cpu_pct bus_pct jumps commands tail_KiB span_KiB'.split()


def schedule(extra,region,phase,boundary,stop,pressure_at,*,mode):
    """Same 128 KiB trigger. Once pressure binds, assume it persists."""
    assert not (extra or phase or boundary)
    width,delay = PLANS[mode]
    off = 0
    while True:
        marker = off if off<256 else 192 if off==256 else off-128
        if marker>=stop:
            return
        wide = off>=START+delay and (pressure_at is None or marker<pressure_at)
        n = width if wide else 128
        yield marker,off,n
        off += n


def controls():
    raw = (Path(__file__).resolve().parents[1]/'sched00/results.json').read_bytes()
    require(sha(raw)=='e3a7d31a6fe0dd108cbaf37bc43e568aea69f1233e27586f414596efb04d830b','SCHED')
    sched = json.loads(raw)
    u = opt02.report(opt02.load())['physical']['LDMIA-U']
    require(u['total']==sched['physical']['u02'],'U-02 input')
    g = list(schedule(0,4096,0,False,END,None,mode='B'))
    require(g==grants(0,4096,0,False,END),'old grants')
    wide = [x for x in g if x[2]==512]
    traces = [r['counters'] for r in load() if r['profile']=='GROW512']
    for d in traces:
        require((len(wide),wide[0][0]*1024,wide[-1][0]*1024)==
                (d['grants'],d['first_B'],d['last_B']),'markers')
        require(d['members']['rd0'][2]==2*sum(x[2] for x in g)
                and d['members']['rd1'][2]==0,'volume')
    require(len(traces)==2,'replicates')
    cols = ('MiB_s','read_cpu_ms_MiB','grants','first_B','last_B','sata7042')
    server = source(REF,DIR+'grow512-191/'+INPUTS['multi'])
    require(sha(server)==PIN,'READ01B')
    hot = {}
    for r in json.loads(server):
        if r['test'] not in ('bdi-3-256','bdi-4-128','smb-final/encrypt'):
            continue
        require(r['verified'] and r['members']['md0'][2]==0 and len(r['delivery_ns'])==264,'hot')
        busy = sum(r['cpu'][j] for j in (0,1,2,5,6,7))
        hot[r['test']] = [round(264e9/r['delivery_ns'][-1],4),round(10*busy/264,4),
                          10*r['daemon']/264 if r['daemon'] else None]
    require(len(hot)==3,'hot controls')
    return dict(hot=hot,hot_pin=PIN,local=[{k:d[k] for k in cols} for d in traces], trace_pin=sha((ROOT/'traces.json').read_bytes()),
                eth=tx(),sched_pin=sha(raw), u02=u['total'],cost_range=u['interval_ranges']['cpu_ms_MiB'],
                sim08_32=sched['sim08']['31']['32']['native'])


def trial(mode,ports,q,*,calendar=schedule,**options):
    plan = partial(calendar,mode=mode)
    cfg = dict(cpu=(6,6),bus=512,rate=110 if ports==1 else 76.5)
    cfg.update(options)
    r = run(schedule=plan,ports=ports,queue=q,**cfg)
    sizes = cfg.get('sizes',(264,264))
    commands = issued = span = 0
    for m in sizes[:1] if cfg.get('same') else sizes:
        cut = cfg.get('pressure')
        seq = list(plan(0,4096,0,False,m*M,None if cut is None else cut*M))
        commands += len(seq)
        issued += sum(n for _,_,n in seq)
        span += max(o+n-a for a,o,n in seq)
    require(issued==sum(r['disk_KiB']),'volume accounting')
    useful = (max(sizes) if cfg.get('same') else sum(sizes))*M
    r.update(commands=commands,tail_KiB=issued-useful,span_KiB=span+2*q)
    return {k:r[k] for k in COLUMNS}


def losses(r):
    # No arbitrary weighted score. CPU percent is utilization, not CPU per byte.
    return [-r['both'], *[-x for x in r['rates']], *r['first_ms'],
            *[x for x in r['p99_ms'] if x is not None],
            *[x for x in r['max_ms'] if x is not None],
            r['commands'],r['tail_KiB'],r['span_KiB'],sum(r['jumps'])]


def frontier(rows):
    scores = {k:losses(r) for k,r in rows.items()}
    return [k for k,s in scores.items() if not any(
        t!=s and all(x<=y for x,y in zip(t,s,strict=True)) for t in scores.values())]


def mixed(check):
    # Optimistic constant-cost residual capacity. No model of recovery or error.
    cases = {}
    for rate in (8,16,32):
        for peer in (40,100):
            for cost in sorted([check['u02']['cpu_ms_MiB'],*check['cost_range']]):
                interrupt = round(10*rate*cost)
                cfg = dict(speed=100-rate,peer=peer-rate,interrupt_us=interrupt,
                           bus=512-2*rate)
                r = trial('N',2,128,**cfg)
                cases[f'{rate}-{peer}-{cost:.3f}'] = [r[k] for k in
                    ('both','rates','p99_ms','cpu_pct')]+[interrupt]
    return cases


def contrasts(check):
    hot = check['hot']
    smb,_,worker = hot['smb-final/encrypt']
    app,phase,cost = {},{},{}
    for k in PLANS:
        for ports in (1,2):
            for q in (128,320):
                # Optimistic shared CPU, cap encrypted consumer at measured hot GET.
                r = trial(k,ports,q,cpu=(6,worker),passes=(2,4),pace=(0,smb))
                app[f'{k}-{ports}-{q}'] = [r['rates'],r['first_ms'],r['cpu_pct']]
        for us in (11000,11900,12000,12100,13000):
            r = trial(k,2,0,delay_us=us)
            phase[f'{k}-{us}'] = [r['both'],sum(r['jumps'])]
        per_mib = len(list(schedule(0,4096,0,False,END,None,mode=k)))/264
        for per_read in (0,20,100):
            work = 6+per_read*per_mib/1000
            for q in (128,320):
                r = trial(k,2,q,cpu=(work,work))
                cost[f'{k}-{per_read}-{q}'] = [round(work,4),r['both'],r['cpu_pct']]
    return dict(encrypted=app,phase=phase,per_read=cost)


def suite():
    check = controls()
    grid,table = {},{}
    for ports in (1,2):
        for q in (0,128,320):
            for name,args in SCENARIOS.items():
                rows = {k:trial(k,ports,q,**args) for k in PLANS}
                key = f'{ports}-{q}-{name}'
                grid[key] = rows
                table[key] = dict(pareto=frontier(rows),rows={k:list(r.values()) for k,r in rows.items()})
    robustness = {}
    for k in PLANS:
        base = [r['B'] for r in grid.values()]
        alt = [r[k] for r in grid.values()]
        ratios = [a['both']/b['both'] for a,b in zip(alt,base)]
        robustness[k] = dict(frontiers=sum(k in t['pareto'] for t in table.values()),
                             faster=sum(x>1 for x in ratios),slower=sum(x<1 for x in ratios),
                             extremes=[min(ratios),max(ratios)],
                             reader2_first_worse=sum(a['first_ms'][1]>b['first_ms'][1]
                                                     for a,b in zip(alt,base)),
                             worst_first2_delta=max(a['first_ms'][1]-b['first_ms'][1]
                                                     for a,b in zip(alt,base)))
    return dict(controls=check,plans=PLANS,scenarios=SCENARIOS,columns=COLUMNS,
                cases=table,robustness=robustness,maintenance=mixed(check),contrasts=contrasts(check))


if __name__=='__main__':
    print(json.dumps(suite(),sort_keys=True,separators=(',',':'),allow_nan=False))
