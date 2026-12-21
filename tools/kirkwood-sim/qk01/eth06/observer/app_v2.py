"""APP-v2. Pure offline reduction of verified, prospective S1 standby GETs.

Rows are projections, not raw archives. The external verifier owns the frozen
ID list, component hashes, clocks, guards, discovery, custody and trace replay.
Never select, authorize a load, assign a provider or train a model here.
"""
from itertools import combinations
from statistics import median
import re

NS = 10**9
TICK = NS // 100
MIB = 2**20
PPM = 10**6
SIZE = 49 * MIB
FIXTURE = 'aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62'
PHASES = {'aa': 12, 'ab': 28, 'end': 30}
ORDERS = ('ABDC', 'BCAD', 'CDBA', 'DACB')
# MEM-03 (de481ecd...) counter, worker and skew rules. Nanoseconds unless noted.
P = dict(cap_B=8*MIB, drift_ppm=1000, skew_per_side_ns=600_000_000,
         worker_min_coverage_ppm=800_000, worker_max_coverage_delta_ppm=100_000)
# MEM-03 closure (850d4e5a...). Floor, absolute cap, cap in ppm of the 12 readings.
LIMITS = {
    'busy_ns': (100_000_000, None, 100_000),
    'elapsed_ns': (10_000_000, None, 150_000),
    'max_frame_ns': (100_000_000, NS, None),
    'max_pause_ns': (100_000_000, NS, None),
    'peak_rss_kib': (4096, 8192, None),
    'retained_kib': (4096, 8192, None),
    'first_response_ns': (100_000_000, NS, None),
    'worker_busy_ns': (100_000_000, None, 100_000),
    'dashboard_p95_ns': (400_000_000, 500_000_000, None),
}
SIDES = ('nas', 'pc')
RTO = ('total_rto', 'total_rto_recoveries', 'total_rto_time')
NET = ('retrans_B_per_MiB', 'retrans_segments_per_MiB', 'total_rto',
       'total_rto_recoveries', 'total_rto_time_ms')


def schedule():
    """Expected positions, independent of the externally pinned identifiers."""
    result = []
    for phase, orders in [('aa', ('AA',)*6), ('ab', ORDERS), ('end', ('AA',))]:
        for pair, order in enumerate(orders, 1):
            for position, arm in enumerate(order, 1):
                result.append(dict(phase=phase, pair=pair, position=position,
                                   arm=arm, order=order))
    return result


def need(ok, what):
    if not ok:
        raise ValueError(what)


def uint(v):
    return type(v) is int and v >= 0


def digest(v):
    return type(v) is str and re.fullmatch('[a-f0-9]{64}', v) and v != '0'*64


# Preserve historical standalone window checks and absolute error accounting.
def marks(row):
    start,end = row['start_ns'],row['end_ns']
    need(uint(start) and uint(end) and start < end, 'GET interval')
    frames = row['frames']
    need(len(frames) == 7 and all(len(f)==3 and all(map(uint,f)) for f in frames)
         and [f[0] for f in frames] == [P['cap_B']]*6+[MIB], 'frame geometry')
    previous = start
    for _,a,b in frames:
        need(previous <= a < b <= end, 'READ clock')
        previous = a
    sinks=row['sink_ns']
    need(len(sinks)==7 and all(map(uint,sinks)) and all(a<b for a,b in zip(sinks,sinks[1:]))
         and all(f[2]<=t for f,t in zip(frames,sinks)) and sinks[-1]<=end,
         'sink ordering or unresolved READ')
    edges = [start]+sinks+[end]
    pauses = [b-a for a,b in zip(edges,edges[1:])]
    spans = [b-a for _,a,b in frames]
    return dict(elapsed_ns=end-start,frame_spans_ns=spans, pauses_ns=pauses,
                frame_payload_B=[f[0] for f in frames],
                max_frame_ns=max(spans),max_pause_ns=max(pauses))


def counters(before,after,start,end):
    for p in (before,after):
        need(all(uint(p[k]) for k in ('send_ns','reply_ns','uptime_ns'))
             and p['send_ns'] < p['reply_ns'] and len(p['ticks'])==8
             and all(map(uint,p['ticks'])), 'counter endpoint')
        width = p['reply_ns']-p['send_ns']
        latest = p.get('uptime_end_ns',p['uptime_ns'])
        need(uint(latest) and 0<=latest-p['uptime_ns']<=width+TICK+width//1000+1, 'uptime span')
    need(('uptime_end_ns' in before)==('uptime_end_ns' in after),'partial uptime')
    need(before['reply_ns']<=start and end<=after['send_ns'],'uncovered work')
    min_host=after['send_ns']-before['reply_ns']
    max_host=after['reply_ns']-before['send_ns']
    err=TICK+(max_host*P['drift_ppm']+PPM-1)//PPM
    diff=after['uptime_ns']-before['uptime_ns']
    need(min_host-err<=diff<=max_host+err,'NAS vs host duration')
    delta=[b-a for a,b in zip(before['ticks'],after['ticks'])]
    need(min(delta)>=0 and sum(delta)>0,'counter reset')
    total=sum(delta)*TICK
    busy=sum(delta[i] for i in (0,1,2,5,6))*TICK
    need(busy>0 and min_host-8*TICK-err<=total<=max_host+8*TICK+err and
         busy<=max_host+5*TICK+err, 'single-core accounting')
    if 'uptime_end_ns' in before:
        need(after['uptime_ns']-before['uptime_end_ns']-9*TICK<=total<=
             after['uptime_end_ns']-before['uptime_ns']+9*TICK, 'narrow uptime')
    return dict(busy_ns=busy,system_ns_per_smb_mib=busy//49,
                cpu_delta=delta,cpu_total_ns=total,busy_ppm=busy*PPM//total,
                work_ns=end-start,pre=[start-before['reply_ns'],start-before['send_ns']],
                post=[after['send_ns']-end,after['reply_ns']-end],
                scope='stat' if 'uptime_end_ns' in before else 'endpoint')


def worker(row,issues):
    w = row['worker']
    if w is None:
        issues.append('missing_worker')
        return {}
    need(w['same_pid_start'] is True and all(uint(w[k]) for k in
         ('start_ns','end_ns','cpu_ticks','peak_rss_kib','minflt','majflt')),
         'worker identity or values')
    span = w['end_ns']-w['start_ns']
    busy = w['cpu_ticks']*TICK
    need(span>0 and busy<=span+2*TICK and w['peak_rss_kib']>0, 'worker CPU span')
    duration = row['end_ns']-row['start_ns']
    # Bracket NAS monotonic times using client RPCs plus centisecond quantisation.
    left,right=row['before'],row['after']
    err=TICK+(right['reply_ns']-left['send_ns'])//1000+1
    low=max(p['uptime_ns']-p['reply_ns']-err for p in (left,right))
    high=min(p['uptime_ns']-p['send_ns']+err for p in (left,right))
    need(low<=high,'incompatible boot clocks')
    # Lower bound of overlap for all admissible host/NAS clock offsets.
    coverage=min(max(0,min(w['end_ns'],row['end_ns']+offset)-
                      max(w['start_ns'],row['start_ns']+offset)) for offset in (low,high))
    cover=coverage*PPM//duration
    if w['start_ns']<row['start_ns']+high-P['skew_per_side_ns'] or \
       w['end_ns']>row['end_ns']+low+P['skew_per_side_ns']:
        issues.append('worker_extra_span')
    if cover<P['worker_min_coverage_ppm']:
        issues.append('worker_sample_span')
    if w['majflt']:
        issues.append('major_fault')
    return dict(worker_busy_ns=busy,worker_span_ns=span,worker_coverage_min_ppm=cover,
                peak_rss_kib=w['peak_rss_kib'],minflt=w['minflt'],majflt=w['majflt'])


def contrast(a,b,metrics):
    issues=[]
    if a['scope']!=b['scope']:
        issues.append('counter_scope')
    skew={side:max(a[side][1]-b[side][0],b[side][1]-a[side][0]) for side in ('pre','post')}
    if max(skew.values())>P['skew_per_side_ns']:
        issues.append('counter_skew')
    if 'worker_coverage_min_ppm' in a and 'worker_coverage_min_ppm' in b:
        if abs(a['worker_coverage_min_ppm']-b['worker_coverage_min_ppm'])>P['worker_max_coverage_delta_ppm']:
            issues.append('worker_span_mismatch')
    values={k:b[k]-a[k] for k in metrics if k in a and k in b}
    if set(values)!=set(metrics):
        issues.append('incomplete_metrics')
    return dict(from_id=a['id'],to_id=b['id'],delta=values,issues=issues,skew_ns=skew,
                observed_busy_saving_ns=a['busy_ns']-b['busy_ns'],
                work_busy_saving_lower_ns=a['busy_ns']-b['busy_ns']-10*TICK-a['pre'][1]-a['post'][1],
                worker_delta_sampled_ns=(b['worker_busy_ns']-a['worker_busy_ns']
                                         if 'worker_busy_ns' in b and 'worker_busy_ns' in a else None))


def dispersion(values):
    """Report unscaled MAD. Nulls never become events or measurements."""
    v = [x for x in values if x is not None]
    if not v:
        return dict(n=0, missing=len(values), median=None, mad=None, lo=None, hi=None)
    mid = median(v)
    return dict(n=len(v), missing=len(values)-len(v), median=mid,
                mad=median(abs(x-mid) for x in v), lo=min(v), hi=max(v))


def network(tcp, issues):
    need(tcp['continuous'] is True, 'socket continuity')
    result = {}
    for side in SIDES:
        delta = tcp['hosts'][side]['delta']
        need(all(uint(delta[k]) for k in ('total_retrans', 'bytes_retrans')), 'TCP deltas')
        need(all(uint(delta.get(k)) or delta.get(k) is None for k in RTO), 'RTO deltas')
        missing = [k for k in RTO if delta.get(k) is None]
        if missing:
            issues.append('missing_rto_'+side)
        result[side] = dict(
            retrans_B=delta['bytes_retrans'], retrans_segments=delta['total_retrans'],
            retrans_B_per_MiB=delta['bytes_retrans']/49,
            retrans_segments_per_MiB=delta['total_retrans']/49,
            retrans_B_per_payload_B=delta['bytes_retrans']/SIZE,
            total_rto=delta.get('total_rto'),
            total_rto_recoveries=delta.get('total_rto_recoveries'),
            total_rto_time_ms=delta.get('total_rto_time'), missing=missing)
    nas = result['nas']
    need(uint(tcp['bytes_delta']) and tcp['bytes_delta'] >= SIZE and
         uint(tcp['retrans_delta']) and tcp['retrans_delta'] == nas['retrans_segments'] and
         uint(tcp['bytes_retrans_delta']) and tcp['bytes_retrans_delta'] == nas['retrans_B'],
         'sender projection')
    return result


def telemetry(row, dashboard, issues):
    need(type(dashboard) is bool and row['benchmark_dashboard'] is dashboard, 'dashboard profile')
    if not dashboard:
        need(all(uint(row[k]) and row[k] == 0 for k in
                 ('dashboard_requests', 'dashboard_count', 'dashboard_errors'))
             and row['dashboard_p95_ns'] is None and row.get('dashboard_raw', []) == [],
             'unexpected dashboard data')
        return {}
    raw = row['dashboard_raw']
    need(type(raw) is list, 'dashboard proof')
    prior = 0
    valid = []
    count = 0
    for p in raw:
        t, end = p['start_ns'], p['end_ns']
        need(uint(t) and uint(end) and prior <= t < end and type(p['ok']) is bool
             and (not p['ok'] or p['http_status'] == 200), 'dashboard points')
        prior = end
        if row['start_ns'] <= t < row['end_ns']:
            count += 1
            if p['ok']:
                valid.append(end-t)
    errors = count-len(valid)
    p95 = sorted(valid)[(95*len(valid)-1)//100] if valid else None
    need(uint(row['dashboard_count']) and row['dashboard_count'] == count and
         uint(row['dashboard_errors']) and row['dashboard_errors'] == errors and
         row['dashboard_p95_ns'] == p95, 'dashboard summary')
    if len(valid) < 3 or errors:
        issues.append('dashboard_coverage')
    return dict(dashboard_count=count, dashboard_errors=errors, dashboard_p95_ns=p95)


def measure(row, dashboard=False):
    """One complete GET. An observed transport event is not itself a veto."""
    need(row['status']=='success' and row['guard_causes']==[] and row['md_state']=='idle'
         and all(row[k] is True for k in ('cleanup_verified', 'postflight_verified',
                                         'discovery_verified', 'transport_verified',
                                         'standby_edges_verified')), 'guard, service or cleanup')
    need(row['mode']=='e08-standby' and row['load']=='solo' and row['nfs'] is None and
         row['provider'] is row.get('provider_actual') is None and row['probes']=='off'
         and row.get('fit_allowed',False) is False, 'profile')
    need(uint(row['bytes']) and row['bytes']==SIZE and row['sha256']==FIXTURE, 'payload')
    issues = []
    s = marks(row)
    s.update(counters(row['before'],row['after'],row['start_ns'],row['end_ns']))
    s.update(worker(row,issues))
    s.update(telemetry(row,dashboard,issues))
    if row['retained_kib'] is None:
        issues.append('missing_retained')
    else:
        need(type(row['retained_kib']) is int, 'retained RSS')
        s['retained_kib'] = row['retained_kib']
    if 'worker_busy_ns' in s:
        s['worker_ns_per_smb_mib'] = s['worker_busy_ns']//49
    net = network(row['tcp'],issues)
    return dict(s, id=row['id'], arm=row['arm'], phase=row['phase'], issues=issues,
                first_response_ns=row['frames'][0][2]-row['start_ns'],
                smb_Bps=SIZE*NS//s['elapsed_ns'], network=net,
                legacy_retrans_veto=bool(net['nas']['retrans_segments']))


def summary(samples, keys):
    """Per cohort. Never pool stock references, quartets or trailing controls."""
    net = {}
    for side in SIDES:
        rows = [s['network'][side] for s in samples]
        counts = [r['total_rto'] for r in rows if r['total_rto'] is not None]
        net[side] = dict(
            n=len(rows), rto_observed_gets=len(counts), gets_with_rto=sum(v>0 for v in counts),
            gets_with_retrans=sum(r['retrans_segments']>0 for r in rows),
            total_rto=sum(counts) if len(counts)==len(rows) else None,
            spread={k:dispersion([r[k] for r in rows]) for k in NET})
    return dict(n=len(samples), network=net,
                spread={k:dispersion([s.get(k) for s in samples])
                        for k in (*keys, 'smb_Bps','system_ns_per_smb_mib')})


def paired(a,b,keys,limits=None):
    """b - a. Application and transport occupy distinct namespaces."""
    p = contrast(a,b,keys)
    p['network_delta'] = {}
    p['rto_exposed'] = {}
    for side in SIDES:
        x,y = a['network'][side], b['network'][side]
        p['network_delta'][side] = {
            k: y[k]-x[k] if x[k] is not None and y[k] is not None else None for k in NET}
        p['rto_exposed'][side] = [None if z['total_rto'] is None else z['total_rto']>0
                                  for z in (x,y)]
    if limits is not None:
        p['adverse'] = [k for k,v in p['delta'].items() if v>limits[k]['margin']]
        p['drift_exceeded'] = [k for k,v in p['delta'].items() if abs(v)>limits[k]['margin']]
    return p


def pair_spread(pairs,keys):
    return dict(
        application={k:dispersion([p['delta'].get(k) for p in pairs]) for k in keys},
        network={side:{k:dispersion([p['network_delta'][side][k] for p in pairs]) for k in NET}
                 for side in SIDES})


def control(samples,keys):
    need(len(samples)==12, 'six pairs required')
    pairs = [paired(a,b,keys) for a,b in zip(samples[::2],samples[1::2])]
    drift = paired(samples[0],samples[-1],keys)
    issues = {i for x in [*samples,*pairs,drift] for i in x['issues']}
    if len({s['scope'] for s in samples})!=1:
        issues.add('scope_drift')
    limits = {}
    for k in keys:
        if any(k not in p['delta'] for p in pairs):
            continue
        floor,cap,ppm = LIMITS[k]
        magnitudes = sorted(abs(p['delta'][k]) for p in pairs)
        if cap is None:
            cap = int(median(s[k] for s in samples)*ppm//PPM)
        limits[k] = dict(margin=max(floor,magnitudes[-1]), cap=cap,
                         observed=magnitudes[-1], second_largest=magnitudes[-2])
    unstable = [k for k,v in limits.items() if v['margin']>v['cap']]
    exceeded = [k for k,v in limits.items() if abs(drift['delta'][k])>v['margin']]
    return dict(pairs=pairs, drift=drift, limits=limits, unstable=unstable,
                drift_exceeded=exceeded, issues=sorted(issues),
                within_historical_margins=not (issues or unstable or exceeded),
                paired_spread=pair_spread(pairs,keys),
                first_half=summary(samples[:6],keys),second_half=summary(samples[6:],keys))

def comparison(groups,first,second,keys,limits):
    pairs = []
    for group in groups:
        lookup = {s['arm']:s for s in group}
        order = ''.join(k for k in lookup if k in (first,second))
        pairs.append(dict(paired(lookup[first],lookup[second],keys,limits),order=order))
    savings = [p['observed_busy_saving_ns'] for p in pairs]
    margin = limits['busy_ns']['margin']
    by_order = {order:median(s for p,s in zip(pairs,savings) if p['order']==order)
                for order in (first+second,second+first)}
    loo = []
    for i,p in enumerate(pairs):
        remainder = savings[:i]+savings[i+1:]
        loo.append(dict(omitted_quartet=i+1, median_saved_busy_ns=median(remainder),
                        omitted_rto_exposure=p['rto_exposed'],
                        remaining_all_positive=min(remainder)>0))
    return dict(pairs=pairs, paired_spread=pair_spread(pairs,keys),
                median_saved_busy_ns=by_order,all_favorable=min(savings)>0,
                above_margin=min(savings)>0 and min(by_order.values())>margin,
                n_strictly_above_margin=sum(v>margin for v in savings),
                adverse=any(p['adverse'] for p in pairs),
                positive_work_lower_bound=all(p['work_busy_saving_lower_ns']>0 for p in pairs),
                leave_one_out_descriptive=loo)


def _identity(rows,expected):
    """Check internal consistency only. The caller verifies the exact signed plan."""
    ids,proofs = set(),set()
    fixed,builds,runners = {},{},{}
    previous = 0
    for i,(r,spec) in enumerate(zip(rows,expected)):
        need(all(type(r[k]) is type(v) and r[k]==v for k,v in spec.items()), 'slot order')
        sid = r['id']
        need(type(sid) is str and re.fullmatch('[a-zA-Z0-9_-]{1,128}',sid) and sid not in ids,
             'invalid or repeated ID')
        ids.add(sid)
        need(r['source_kind'] in ('physical','synthetic'), 'source')
        for k in ('client_sha256','boot_sha256','runner_sha256','build_sha256','raw_sha256'):
            need(digest(r[k]),'missing digest')
        for k in ('client_sha256','boot_sha256','source_kind'):
            need(fixed.setdefault(k,r[k])==r[k], 'mixed series')
        need(runners.setdefault(r['phase'],r['runner_sha256'])==r['runner_sha256'], 'runner drift')
        need(builds.setdefault(r['arm'],r['build_sha256'])==r['build_sha256']
             and len(set(builds.values()))==len(builds), 'build drift or shared arm')
        need(r['raw_sha256'] not in proofs, 'duplicate evidence')
        proofs.add(r['raw_sha256'])
        if r['status']=='interrupted':
            need(i==len(rows)-1 and type(r['guard_causes']) is list and
                 type(r['work_completed']) is bool, 'interruption ordering')
            continue
        need(r['status']=='success' and uint(r['before']['send_ns'])
             and r['before']['send_ns']>previous, 'order or overlap')
        previous=r['after']['reply_ns']


def reduce_series(rows,phase='aa',*,dashboard=False):
    """Reduce a cumulative aa/ab/end prefix. No acquisition and no ranking.

    Incomplete series expose measured samples only. An optional final interrupted
    record can carry lower_bound_ns or bytes_observed, never an imputed duration.
    An inconsistent projection raises ValueError.
    """
    try:
        return _reduce(list(rows),phase,dashboard)
    except (KeyError,TypeError,IndexError,AttributeError,OverflowError) as exc:
        raise ValueError('malformed APP-v2 projection') from exc


def _reduce(rows,phase,dashboard):
    need(type(dashboard) is bool and phase in PHASES and len(rows)<=PHASES[phase], 'phase')
    expected = schedule()[:PHASES[phase]]
    _identity(rows,expected)
    keys = [k for k in LIMITS if dashboard or k!='dashboard_p95_ns']
    out = dict(schema='sys01-app-v2', through=phase, benchmark_dashboard=dashboard,
               source_kind=rows[0]['source_kind'] if rows else None, fit_allowed=False,
               predictive_score=None, automatic_promotion=False, authorizes_load=False,
               required=PHASES[phase], attempted=len(rows), decision='descriptive_only',
               independent_on_required=True, issues=[], samples=[],
               unstarted=expected[len(rows):])
    if rows and rows[-1]['status']=='interrupted':
        stopped = rows.pop()
        fields = {}
        for k in ('lower_bound_ns','bytes_observed'):
            val=stopped.get(k)
            need(val is None or (uint(val) and (k!='bytes_observed' or val<=SIZE)), 'censored bound')
            fields[k]=val
        out['interruption'] = dict(fields,id=stopped['id'],work_completed=stopped['work_completed'],
                                   guard_cause_count=len(stopped['guard_causes']),elapsed_ns=None)
        out['issues'].append('interrupted')
    samples = out['samples']
    for row in rows:
        s = measure(row,dashboard)
        samples.append(s)
        out['issues'].extend(s['issues'])
    out['completed'] = len(samples)
    out['legacy_retrans_veto_ids'] = [s['id'] for s in samples if s['legacy_retrans_veto']]
    out['by_phase_arm'] = {name+'-'+arm:summary(group,keys)
                           for name in PHASES for arm in 'ABCD'
                           if (group:=[s for s in samples if s['phase']==name and s['arm']==arm])}
    if len(samples)<PHASES[phase]:
        out['issues'].append('incomplete_series')
        return out
    # Incomplete service coverage remains descriptive. A missing RTO counter is
    # not a measured zero. Observed retransmission and RTO values never gate.
    if out['issues']:
        out['decision']='suspended'
        return out
    aa = out['aa'] = control(samples[:12],keys)
    if not aa['within_historical_margins']:
        out.update(decision='suspended', issues=['aa_unstable_or_incomparable'])
        return out
    if phase=='aa':
        out['decision']='aa_review_required'
        return out
    groups = [samples[i:i+4] for i in range(12,28,4)]
    limits = aa['limits']
    out['contrasts']={}
    for x,y in combinations('ABCD',2):
        c = out['contrasts'][y+'-'+x] = comparison(groups,x,y,keys,limits)
        for p in c['pairs']:
            out['issues'].extend(p['issues'])
    out['interaction_ns']=[sum((1 if s['arm'] in 'AD' else -1)*s['busy_ns'] for s in g)
                            for g in groups]
    if phase=='ab':
        out['issues'].append('end_control_pending')
        out['decision']='suspended'
        return out
    stock = [s for s in samples[12:28] if s['arm']=='A']
    checks = out['stock_controls']={}
    for k,a,b in [('within_ab',stock[0],stock[-1]), ('final_pair',samples[-2],samples[-1]),
                  ('overall',samples[0],samples[-1])]:
        z = checks[k] = paired(a,b,keys,limits)
        out['issues'].extend(z['issues'])
        if z['drift_exceeded']:
            out['issues'].append('stock_drift_'+k)
    out['decision']='suspended' if out['issues'] else 'review_required'
    return out
