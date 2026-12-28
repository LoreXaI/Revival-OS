"""Paired CPU and delivery accounting, separate pre-period and outcome clocks."""
from hashlib import sha256
import json
from statistics import mean
from pathlib import Path
from sim07.model import Case, simulate
from sim07.score import PUBLIC
from sim07.check import split_time
from sim07.guest.b04.reduce import calculate as b04
from .forecast import forecast, plan, utilization

TARGET = PUBLIC.parent/'v2'
PIN = 'fb5bd747b4ea84cafb97356817679227b6c3d9853693c7192fe206942b9a3b72'
B04 = 'fb0dce4c351c6f8d519481ad478a9bbd8a3ebe5194f76efa93fa56d90aaaeaa4'


def difference(a,b):
    return [v-u for u,v in zip(a,b,strict=True)]


def cpu(delta):
    frac = utilization(delta)
    return dict(ticks=delta, busy_pct=100*frac, busy_s=(sum(delta)-delta[3]-delta[4])/100,
                duration_s=sum(delta)/100)


def archive():
    raw = (PUBLIC/'sim07-arm926-b04.json').read_bytes()
    if sha256(raw).hexdigest()!=B04:
        raise ValueError('B04 changed')
    source=json.loads(raw)['source']
    rows=b04(source)
    controls=[]
    for run,row in zip(source['runs'],rows,strict=True):
        edges=run['edges']
        info=cpu(difference(edges['first'][0],edges['last'][0]))
        controls.append(dict(cap=row['read_MiB'], state=row['md'], cpu=info,
                             elapsed_s=row['duration_ns']/1e9, parts_ns=split_time(row),
                             md_mib=(row['md_sector_delta'] or 0)/2048))
    result={}
    for size in (1,8):
        idle=[x for x in controls if x['cap']==size and x['state']=='idle']
        concurrent=next(x for x in controls if x['cap']==size and x['state']=='check')
        change=[v-mean(x['cpu']['ticks'][i] for x in idle)
                for i,v in enumerate(concurrent['cpu']['ticks'])]
        elapsed=concurrent['elapsed_s']-mean(x['elapsed_s'] for x in idle)
        start=simulate(Case('smb'+str(size)),True)
        mixed=simulate(Case('smb'+str(size),disk='ram-raid1-check'),True)
        def run_queue(y):
            return sum(y['primary_wait_us'].get(k,0) for k in ('irq','task','napi','deferred'))
        extra = mixed['duration_us']-start['duration_us']
        queued = run_queue(mixed)-run_queue(start)
        gap = (concurrent['parts_ns']['submit_to_recv'] -
               mean(x['parts_ns']['submit_to_recv'] for x in idle))/1e9
        busy=(sum(change)-sum(change[3:5]))/100
        result[str(size)]=dict(delta_s=elapsed, outstanding_delta_s=gap,
             delta_ticks=change, delta_busy_s=busy, delta_system_s=change[2]/100,
             delta_system_per_delta_busy=change[2]/100/busy,
             apparent_extra_busy_s_per_mib=busy/concurrent['md_mib'],
             original_model=dict(idle_busy_pct=start['busy_pct'],check_busy_pct=mixed['busy_pct'],
                                 check_mib_s=mixed['md']['MiB_s'],extra_s=extra/1e6,
                                 extra_run_queue_s=queued/1e6, extra_other_s=(extra-queued)/1e6,
                                 md_cpu_s=mixed['actor_us']['md']/1e6))
    return dict(controls=controls,comparison=result, fit=False)


def period(left,right):
    stats=cpu(difference(left['cpu_ticks'],right['cpu_ticks']))
    members=[(right[k][2]-left[k][2])/2048 for k in ('sdb_stat','sdc_stat')]
    if min(members)<0 or left['end_ns']>=right['start_ns']:
        raise ValueError('overlap, missing or negative progress')
    return dict(cpu=stats,read_mib=members,guest_s=right['uptime_s']-left['uptime_s'],
                pc_range_s=[(right['start_ns']-left['end_ns'])/1e9,(right['end_ns']-left['start_ns'])/1e9])


def evaluate(rows):
    flags=plan()['criteria']
    active=[r for r in rows if r['cap'] is not None]
    first,last=rows[0]['rate'],rows[-1]['rate']
    for r in active:
        expected=r['estimate']['ratio']
        errors=dict(actual=r['rate']/first, expected=expected,
                    baseline=plan()['comparison_linear_only'][str(r['cap'])],
                    last_idle=r['rate']/last,alternate_idle=r['rate']/mean([first,last]))
        errors.update(error=expected-errors['actual'],baseline_error=errors['baseline']-errors['actual'])
        r['score']=errors
    ordered=[x['cap'] for x in sorted(active,key=lambda a:-a['rate'])]
    mae=mean(abs(x['score']['error']) for x in active)
    baseline=mean(abs(x['score']['baseline_error']) for x in active)
    tests=dict(beat_linear=mae<baseline,
               errors=all(abs(x['score']['error'])<=flags['max_abs_error_ratio'] for x in active),
               order=len(set(x['rate'] for x in active))==len(active) and ordered==flags['strict_order_MiB_s'],
               stable_idle=abs(last/first-1)<=flags['max_idle_rate_drift'],
               busy_idle=all(x['get']['cpu']['busy_pct']>=flags['min_busy_pct_idle_GET']
                             for x in (rows[0],rows[-1])))
    return dict(rows=rows,mae=mae,baseline_mae=baseline, tests=tests, passed=all(tests.values()),
                continuity=all(x['pauses']==flags['pauses_ge500ms'] for x in rows))

B05 = '669e1d70a4d4e21f1a7d38bea86bdee1261ce09909cd9b90714172f46d95ef72'


def validation():
    from .guest.reduce import validate
    raw=(TARGET/'sim07b-arm926-b05.json').read_bytes()
    freeze=Path(__file__).with_name('freeze.json').read_bytes()
    if sha256(raw).hexdigest()!=B05 or sha256(freeze).hexdigest()!=PIN or json.loads(freeze)!=plan():
        raise ValueError('input or frozen model changed')
    doc=json.loads(raw)
    validate(doc)
    source=doc['source']
    if source['plan']['freeze_sha256']!=PIN:
        raise ValueError('guest protocol')
    rows=[]
    for run,w,limit in zip(source['runs'],doc['windows'],plan()['cap_KiB_s'],strict=True):
        if w['md_cap_KiB_s']!=limit:
            raise ValueError('cap or order mismatch')
        lead=period(run['pre']['md'],run['before']['md'])
        get=period(run['before']['md'],run['after']['md'])
        cap=limit//1024 if limit else None
        estimate=forecast(cap,rows[0]['lead']['cpu']['ticks'],lead['cpu']['ticks'],lead['read_mib']) if cap else None
        if cap and min(get['read_mib'])<=0:
            raise ValueError('stalled members')
        rows.append(dict(cap=cap,lead=lead,get=get,estimate=estimate,rate=49e9/w['duration_ns'],
                         pauses=w['pauses_ge_500ms'],max_gap_ms=w['max_gap_ns']/1e6))
    # Secondary attribution check only, never fed into the predictor.
    for r in rows[1:-1]:
        r['audit']={}
        for key in ('lead','get'):
            obs=r[key]
            amount=mean(obs['read_mib'])
            idle=mean(x[key]['cpu']['busy_s'] for x in (rows[0],rows[-1]))
            r['audit'][key]=dict(mean_member_mib_s=amount/obs['guest_s'],
                delta_busy_s_per_mean_member_mib=(obs['cpu']['busy_s']-idle)/amount)
    return evaluate(rows)


def report():
    old, new = archive(), validation()
    anchor=next(x for x in new['rows'] if x['cap']==32)['estimate']['ratio']
    for size,delta in old['comparison'].items():
        controls=[r for r in old['controls'] if r['cap']==int(size)]
        def rate(state):
            return mean(49/x['elapsed_s'] for x in controls if x['state']==state)
        ratio=rate('check')/rate('idle')
        delta['retrospective_only']=dict(actual=ratio, B05_at_32=anchor, error=anchor-ratio)
    return dict(schema='sim07b-raid-v1', historical=old, frozen=PIN, guest=B05,
                validation=new,fit=False)
