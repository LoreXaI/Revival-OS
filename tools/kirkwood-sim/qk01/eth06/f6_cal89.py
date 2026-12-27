# SPDX-License-Identifier: GPL-3.0-or-later
"""Derived development set. Never relabel or pass 85 to the historical F5 scorer."""
import json
from hashlib import sha256
from statistics import median

from . import f6_cross
from .f5_84 import ethernet
from .f6_service import ROOT
from .sustained import require

PINS = {
 'ack':'b910c3ffe88e2cd72123381ffa101c1b39caa7bea8fc2081f427ca1a2c11067b',
 'observed':'59f4a832bb27a9042e57762107e0333028024cae797bb4a1f919b8b8b47d75d1',
 'poll':'82a14fc7b0b87c3c12f8cd8aa975606808e943a7e9a399d812d0dad8a42c1393',
 'score':'79fba5343cc9fb364ab517a25719a000ace949a52b4dd8fda3e7bca6b346418c',
 'manifest':'759df6b227aeae5e89e184aefd3d0b1ebc48ab222eb0526da159dcf5ab7cf0be'}


def sources():
    result = {}
    for key, pin in PINS.items():
        raw = (ROOT/'t0-85-v1'/(key+'.json')).read_bytes()
        require(sha256(raw).hexdigest()==pin,key)
        result[key] = json.loads(raw)
    require(all(result[k]['fit_allowed'] is False for k in ('observed','score','manifest','ack')),
            'original contract')
    return result


def derive():
    data = sources()
    off, on, rejected = [], {}, []
    for row in data['observed']['windows']:
        i = row['index']
        if row['status']!='complete':
            rejected.append(i)
            continue
        r = dict(index=i,case=row['case'],phase=row['phase'],outer_irq=row['outer_irq'],
                 busy_ms_mib=row['metrics']['busy_ms_mib'],wall_ns=row['metrics']['duration_ns'])
        if row['phase'].startswith('off'):
            off.append(r)
        else:
            b = row['bank']
            t = b['totals']
            require(not b['lost'] and t['polls']==b['seen']==t['complete']+t['repoll'],'T0 bank')
            on[i] = dict(r,irq=b['irq_entries'],**{k:t[k] for k in
                ('polls','complete','denied','rx_desc','tx_desc','xmit','repoll')})
    require(list(on)==[2,6,7,11] and len(off)==10 and rejected==[4,8,15],'85 ledger')
    fields = ('irq','polls','complete','denied')
    totals = {k:sum(r[k] for r in on.values()) for k in fields}
    require(list(totals.values())==[13216,13293,13216,11],'coverage')
    detail, ack = data['poll'],data['ack']
    hist = detail['target_packets_per_poll']
    seq = ack['first_tail_to_ack_ns']
    require(sum(hist.values())==detail['polls']==3376 and
            detail['polls']-hist['0']==detail['polls_with_target_data']==1547 and
            sum(int(k)*v for k,v in hist.items())==23553 and len(seq)==512 and
            seq[188]==max(seq),'F25 scope')
    controls = {}
    for case in sorted({r['case'] for r in off}):
        rows = [r for r in off if r['case']==case and r['phase']!='off-released']
        both = len(rows)==2
        controls[case] = {}
        for k in ('outer_irq','busy_ms_mib'):
            values = [r[k] for r in rows]
            controls[case][k] = dict(allocated=values, amplitude=max(values)-min(values) if both else None,
                on_minus_midpoint={str(i):r[k]-median(values) for i,r in on.items()
                                   if case==r['case']} if both else None)
    # Counts, not driver constants. Use a single multiplier per direction/metric
    # at fixed write size, dose, MTU, per-window instrumentation and pacing.
    old = {(c['direction'],c['layout']):c['predictions'] for c in ethernet.forecast()['cases']}
    forecast = {}
    for d,index,label in [('tx',2,'driver32'),('rx',6,'poll16')]:
        for layout in ('single','pair'):
            for phase in (['','_half'] if layout=='pair' else ['']):
                cal = old[d,'single'][label]
                ref = old[d,layout][label+phase]
                forecast[d+'-'+layout+phase] = {
                    k:dict(reference=ref[k],scale_num=on[index][k],scale_den=cal[k],
                           estimate=round(on[index][k]*ref[k]/cal[k])) for k in ('irq','polls')}
    checks = []
    for i,case in [(7,'rx-single'),(11,'rx-pair'),(11,'rx-pair_half')]:
        for metric,r in forecast[case].items():
            checks.append(dict(index=i,case=case,metric=metric,actual=on[i][metric],
                former_abs=abs(r['reference']-on[i][metric]),derived_abs=abs(r['estimate']-on[i][metric])))
    cross = f6_cross.run()
    return dict(schema='eth06-f6-derived-89-v1',parent='eth06-t0-85-val',
        authority='Explicit operator reuse for development after archived F5 verdict only',
        fit_allowed=True, independent=False, promotion=False, sources=PINS,
        prior_forecast=data['score']['forecast_sha256'],prior_commit=data['score']['freeze_commit'],
        rejected=rejected,off=off,controls=controls,on=list(on.values()),totals=totals,
        detailed_7=dict(polls=detail['polls'],target=detail['polls_with_target_data'],
            poll_ns=detail['poll_elapsed_ns'],packets_per_poll=hist,
            ack_tail_ns=ack['nearest_rank_ns'],maximum_block=seq.index(max(seq))+1,
            ack_ordered_source='t0-85-v1/ack.json',ack_count=len(seq)),
        forecast=forecast,in_session_checks=checks,
        anchors=dict(per_rx=cross['conditional_rx_per_frame'],
                     verified_read_B=cross['services']['host_verified_read_cap_B'],
                     free_84a={k:round(v['dose_MiB']*1e9/v['body_ns'],3)
                               for k,v in cross['physical_84a']['windows'].items()}),
        scope=['GE0 32 MiB/4 MiB/s RAM. T0 internal totals, including control.',
               'Fit anchors #2 TX and #6 RX. #7 mixed and #11 paired are internal checks.',
               'TX pair extrapolated. No fit of CPU, causal ACK delay, losses, GE1 or free demand.',
               'OFF reference is outer, released kept apart. Different clocks never subtracted.'])


def extract(root):
    """Private replay. Publish only relative durations and target counts, no tuple."""
    from .t0_85 import ack85, report85
    from .t0_85.capture import manual_rx
    from .f25.clock import decode_v2
    from .t0_85.reduce85 import load, read
    sealed = sources()
    close, origins, _ = load(root)
    w = close['windows'][6]
    alias, manifest, _ = origins[w['id']]

    def part(name):
        key = w['id']+'/capture/'+name
        return read(root/alias/key, manifest[key])
    page, raw = part('events.txt'), part('bank2.bin')
    proof = manual_rx(page,raw)
    meta = proof['metadata']
    require(ack85.derive(root)==sealed['ack'] and
            json.loads(json.dumps(report85.detail(meta,raw)))==sealed['poll'],'raw/public mismatch')
    events = decode_v2.decode(raw,meta)['events']
    starts = {e['id']:e['ns'] for e in events if e['kind']=='poll_begin'}
    counts = {}
    for e in events:
        if e['kind']=='rx' and e['payload_B']:
            i = e['begin_id']
            counts[i] = counts.get(i,0)+1
    zero = min(starts.values())
    result = []
    for e in events:
        if e['kind']=='poll_end':
            i = e['begin_id']
            result.append([starts[i]-zero,e['ns']-starts[i],counts.get(i,0),e['work_done']])
    return result


def contention(rows):
    """Exact residual waits assuming only the marked polls block the UP core."""
    require(len(rows)==3376 and sum(r[2] for r in rows)==23553,'poll count')
    prev = total = 0
    by = {}
    for start,duration,frames,work in rows:
        require(prev<=start and duration>0 and 0<=frames<=work<=64,'poll order')
        prev = start+duration
        total += duration
        by.setdefault(str(frames),[]).append(duration)
    def pct(a,p):
        return sorted(a)[(len(a)*p-1)//100]
    def wait(step,phase):
        # Residual delay at hypothetical releases, with no delay elsewhere.
        waits = []
        cursor = 0
        for t in range(phase,prev,step):
            while t>=sum(rows[cursor][:2]):
                cursor += 1
            start,n,_,_ = rows[cursor]
            waits.append(start+n-t if t>=start else 0)
        return dict(n=len(waits),blocked=sum(x>0 for x in waits),mean_ns=round(sum(waits)/len(waits)),
                    p99_ns=pct(waits,99),max_ns=max(waits))
    return dict(columns=['offset_ns','elapsed_ns','target_packets','work_done'],span_ns=prev,
        marked_ns=total,uniform_mean_residual_ns=round(sum(r[1]**2 for r in rows)/(2*prev)),
        conditional={k:dict(n=len(v),median_ns=pct(v,50),p95_ns=pct(v,95)) for k,v in by.items()},
        peer=[dict(period_ns=s,phase_ns=p,**wait(s,p))
              for s in (1_000_000,15_625_000) for p in (0,s//4,s//2,3*s//4)],
        scope='Only mixed #7, first begin to last end, elapsed including probes and IRQ. No sum with CPU.',
        ordered=rows)


def proxies():
    # Dimensionless starting points for a sensitivity grid ONLY. Control traffic
    # is also counted. Do not equate xmit with ACKs or RX descriptors with GRO.
    w = sources()['observed']['windows']
    tx, rx = (w[i-1]['bank']['totals'] for i in (2,6))
    nominal = (32*16)*46
    return (round(nominal/tx['xmit']),round(nominal/tx['rx_desc']),round(nominal/rx['xmit']))
