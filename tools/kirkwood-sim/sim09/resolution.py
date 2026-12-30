"""Observability of savings with counters in 10 ms ticks."""
from pathlib import Path
import subprocess
import sys
import tempfile

from dataset import decode
from diagv3.observations import CAND, HR, TOOLS, source
from diagv3.timing import check
from txreclaim01.observed.reduce import git

TICK_NS = 10_000_000


def probe(pins):
    with tempfile.TemporaryDirectory() as work:
        for name in TOOLS[HR].split():
            code = git(CAND, 'tools/'+HR+name+'.py', pins)
            Path(work, name+'.py').write_bytes(code)
        rows = source(HR+'v2/ge0.json', pins)
        return decode(subprocess.check_output([sys.executable,'-I','-B',
                      Path(__file__).with_name('probe.py'), work],input=rows))


def budget(dose, rate, count, ref_mib, aa_ms_mib):
    check(min(rate, count, dose, ref_mib) > 0 and aa_ms_mib >= 0, 'units')
    events = count*dose/ref_mib
    target = max(TICK_NS*2, aa_ms_mib*1e6*dose)
    return dict(mib=dose, estimated_events=round(events), assumed_AA_ms_MiB=aa_ms_mib,
                min_net_ns_per_event=round(target/events,3), body_s=round(dose/rate,4),
                remaining_s_before_drain=round(30-0.1-dose/rate,4),
                net_ms={str(ns):round(ns*events/1e6,4) for ns in (100,500,1000,2000)})


def guard(data, pins):
    observed = probe(pins)
    series = observed.pop('blocks')
    check((len(series), sum(series), observed['eligible']) == (255,622,688), 'S1.7 scope')
    rx = data['receive']['ge0']
    check(observed['steady_ns']==rx['ge0-01/1']['observed']['steady']['span_ns'], 'clock')
    # Sliding 1 MiB exposures, correlated samples, not independent trials.
    rolling = [sum(series[i:i+16]) for i in range(len(series)-15)]
    rate = rx['supervise-event/0']['steady_MiB_s']
    return dict(diagnostic_only=True, steady_count=sum(series), **observed,
                per_MiB_min_max=[min(rolling),max(rolling)],
                per_MiB_mean=sum(series)*16/len(series), hypothetical_service_MiB_s=rate,
                doses=[budget(mib,rate,sum(series),len(series)/16,aa)
                       for aa in (0,0.02,0.05,0.1) for mib in (256,512,1024)],
                sliding_1MiB_hist={str(n):rolling.count(n) for n in sorted(set(rolling))})


def quiet(idle):
    result = dict(ordinary_closed=None, causal=False, historical_closed=idle['p4_derived_closed'],
                  historical_open=idle['c96_open'])
    c = idle['ordinary']['closed']
    if c is None:
        return result
    intervals = c['intervals']
    check(len(intervals)==4 and all(sum(d[k] for d in intervals)==c[k] for k in
          ('elapsed_cs','busy_ticks','total_ticks','tasks')), 'idle edges')
    def rates(row):
        return dict(busy_pct=row['busy_pct'], tasks_per_s=round(row['tasks']*100/row['elapsed_cs'],4),
                    scaled_busy_ms={str(s):round(1000*s*row['busy_ticks']/row['total_ticks'],3)
                                    for s in (1,2.5,5,10)})
    result.update(ordinary_closed=rates(c), intervals=[rates(d) for d in intervals],
                  raw=c, descriptive_delta_points_vs_p4=round(c['busy_pct']-
                  idle['p4_derived_closed']['busy_pct'],6))
    return result


def storage(data):
    out = {}
    for kind in ('local','stop16x64','single','tandem'):
        d = [data['storage'][f'{kind}/{i}'] for i in range(8 if kind in ('local','stop16x64') else 6)]
        def measures(x):
            m = x['metrics']
            return dict(rate_MiB_s=m['throughput_Bps']/1048576, p99_ms=m['step_p99_ns']/1e6,
                        frame_busy_ms_MiB=m['frame_busy_ms_MiB'], extra_kib=m['extra_kib'],
                        **{k:x['raw'][k] for k in ('irq7042','NET_RX','NET_TX','frame_softirq_ticks')})
        def diff(i,j):
            a,b = measures(d[i]), measures(d[j])
            return {k:round(a[k]-b[k],6) for k in a}
        rows = dict(AA_abs={k:abs(v) for k,v in diff(1,0).items()})
        for cap in (512,1024):
            ids = [i for i,x in enumerate(d) if x['md_kib']==cap]
            if ids:
                check(len(ids)==2 and d[2]['md_kib']==d[-1]['md_kib']==128,'order')
                rows[str(cap)] = [diff(ids[0],2),diff(ids[1],-1)]
        out[kind] = rows
    return out


def sensitivity(idle, tx, memory):
    """Independent scale comparisons. No subtraction from measured CPU time."""
    rates = [r['busy_pct'] for r in idle['intervals']]
    check(len(rates)==4 and min(rates)>=0 and max(rates)<=100, 'four backgrounds')
    frame = tx['doses'][0]
    check(frame['mib']==256 and frame['assumed_AA_ms_MiB']==0, 'body')
    guard = {ns:round(ms/(10*frame['body_s']),6) for ns,ms in frame['net_ms'].items()}
    # Number of first writes on separate fresh files at equal cost, with
    # untouched eligibility. Not a forecast for one long stream or rewrites.
    from math import ceil
    case = memory['page_vs_20']['tmpfs_first']
    repetitions = {
        str(cost): [ceil(2*TICK_NS/saving) if saving>0 else None for saving in margins]
        for cost,margins in zip(memory['refill_ns'],case['margin_ns'])}
    return dict(observed_standby_pct=rates, duration_s=frame['body_s'],
                constant_standby_equivalent_ms=[round(x*10*frame['body_s'],4) for x in rates],
                guard_signal_pp_by_ns=guard, tmpfs_first_16MiB_plus_37_min_count_20ms=repetitions,
                applied_to_loaded_measurements=False,
                interpretation='Counterfactual constant rates only. No prediction of loaded noise or task timing.')
