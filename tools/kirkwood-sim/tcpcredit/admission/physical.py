# SPDX-License-Identifier: GPL-3.0-or-later
"""TCP-CREDIT-03. Reuse S7/S9 and F2.5 reducers, without opening any interface."""
import argparse
from bisect import bisect_left
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

SIM = Path(__file__).resolve().parents[2]
EVIDENCE = Path('wiki/docs/testing/evidence')
HR = EVIDENCE/'hr-softirq-01/v2'
F25 = EVIDENCE/'eth06/t0-85-v1'
GE0_PIN = 'ece8c64f2c0ff3cda5cebbf42f52ce28c7c17684c2a57b9f856d57ad441bb415'
LO, HI = 1_600_000, 2_000_000


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hr_module(candidate):
    """Use explicit paths so this file does not shadow HR's physical.py."""
    folder = candidate/'tools/hr-softirq-01'
    spec = importlib.util.spec_from_file_location('ge0_archive', folder/'physical.py')
    hr = importlib.util.module_from_spec(spec)
    names = ('physical', 'continuity', 'dispatch', 'periodic', 'trace', 'events', 'distribution', 'reclaim')
    saved = {k:sys.modules.pop(k) for k in names if k in sys.modules}
    sys.path.insert(0, str(folder))
    try:
        spec.loader.exec_module(hr)
    finally:
        sys.path.pop(0)
        for k in names:
            sys.modules.pop(k, None)
        sys.modules.update(saved)
    return hr, {n+'.py':sha(folder/(n+'.py')) for n in names}


def histogram(ds):
    vals = sorted(ds)
    return dict(count=len(vals), ns_1600us_to_lt_2ms=bisect_left(vals, HI)-bisect_left(vals, LO),
                ge_2ms=len(vals)-bisect_left(vals, HI), max_ns=vals[-1] if vals else None)


def first_pending(rows, tid):
    """Deliberately reproduce the preliminary interpretation as negative control."""
    pending = None
    spans = []
    for ns, current, g, e, a in rows:
        if g != 7:
            continue
        wake = e == 2 and a[0] == tid
        running_exit = e == 1 and current == tid and (not a[2] or a[3])
        if pending is None and (wake or running_exit):
            pending = ns, wake and current == tid
        if e == 1 and a[1] == tid and pending is not None:
            spans.append((*pending, ns))
            pending = None
    return spans


def poll_summary(links):
    actions = links['actions']
    polls = [p for a in actions for p in a['polls']]
    check(all(p['ifindex'] == 2 for p in polls), 'unexpected interface')
    batches = [p['rx'] for p in polls]
    return dict(net_rx=len(actions), polls=len(polls), outside_net_rx=len(links['outside']),
                polls_per_action=dict(Counter(a['poll_count'] for a in actions)),
                actions_with_rx=sum(any(p['rx'] for p in a['polls']) for a in actions),
                polls_with_rx=sum(v > 0 for v in batches), rx=sum(batches),
                max_rx=max(batches, default=None), refilled=sum(p['refilled'] for p in polls),
                refill_pending=sum(bool(p['work_rx_refill']) for p in polls),
                full=sum(p['full_budget'] for p in polls), oom=sum(p['oom'] for p in polls),
                poll_duration=histogram(p['duration_ns'] for p in polls),
                rx_refill_unequal=sum(p['rx'] != p['refilled'] for p in polls))


def delay_to_poll(events, rows, links):
    # A proximity measurement only. Discard left edge, non-unique or crossed triggers.
    causes = [c for c in events.irq_causes(rows) if c['ifindex']==2 and c['via_irq'] and not c['irq_none']]
    starts = [c['entry_ns'] for c in causes]
    polls = [p for a in links['actions'] for p in a['polls'] if p['ifindex']==2]
    samples = []
    for prev, cur in zip(polls,polls[1:]):
        if not prev['completed'] or prev['oom'] or cur['oom']:
            continue
        i = bisect_left(starts, prev['end_ns'])
        j = bisect_left(starts, cur['start_ns'])
        if j != i+1 or not causes[i]['rx_mask'] or causes[i]['ns'] >= cur['start_ns']:
            continue
        if i and (prev['start_ns'] <= starts[i-1] or causes[i-1]['ns'] >= prev['end_ns']):
            continue
        samples.append(cur['start_ns']-starts[i])
    return histogram(samples)


def cadence(hr, item):
    blob = hr.restore(item['trace'])
    h, rows = hr.trace.unpack(blob)
    events = hr.trace.events
    rx = item['rx']
    marks = hr.periodic.edges(rx)
    start, end = marks[0], marks[-1]
    check(h['start'] <= rx['start_mono_ns'] < end <= h['end'] and
          rx['mode']=='copy' and item['profile']=='obs' and h['mode']==1, 'COPY bounds')
    # dispatch checks every change of owner, creation, marker and coverage.
    identity = hr.dispatch.report(h, rows, rx)
    tid = identity['inferred_tid']
    segment = [(start, tid, 0, 0, ())]
    segment.extend(r for r in rows if start < r[0] < end)
    segment.append((end, tid, 0, 0, ()))
    sched = events.scheduler(segment, tid)
    waits = sched.pop('away_wake_resume_ns')
    switches = [(a[2], a[3]) for _,pid,g,e,a in segment if (g,e,pid)==(7,1,tid)]
    check(len(waits)==len(switches) and all(t[2] <= u[0] for t,u in zip(waits,waits[1:])),
          'scheduler overlap')
    links = events.net_rx_actions(segment)
    acts = links['actions']
    entries = [a['start_ns'] for a in acts]
    net_spans = [(a['start_ns'],a['end_ns']) for a in acts]
    net_gaps = [(a['end_ns'], b['start_ns']) for a,b in zip(acts,acts[1:])]
    ready_by_gap = hr.dispatch._overlap(marks, ((w,c) for _,w,c in waits))
    blocked_by_gap = hr.dispatch._overlap(marks, ((a,w) for a,w,_ in waits))
    net_by_gap = hr.dispatch._overlap(marks, net_spans)
    count = lambda a,b: bisect_left(entries,b)-bisect_left(entries,a)
    overlap = lambda spans: sum(b-a for a,b in hr.periodic.intersections(spans, net_spans))
    # Include silence from a wait boundary to its first/last vector as well.
    def max_silence(w,c):
        starts = max(0,bisect_left(entries,w)-1)
        cursor, largest = w, 0
        for ns,stop in net_spans[starts:bisect_left(entries,c)]:
            largest = max(largest, ns-cursor)
            cursor = max(cursor,stop)
        return max(largest,c-cursor)

    ready = []
    for (a,w,c), (state,preempt) in zip(waits,switches,strict=True):
        if c-w >= LO:
            block = bisect_left(marks, c)
            check(marks[block-1] <= a, 'completion while away')
            ready.append(dict(block=block+1, switch_out_ns=a-start, ready_ns=w-start,
                              wait_ns=c-w, state=state, preempt=preempt, rx_entries=count(w,c),
                              rx_span_ns=overlap([(w,c)]), max_silent_ns=max_silence(w,c)))
    early = [(a,owner,b) for a,owner,b in first_pending(segment,tid) if b-a >= LO]
    false = [dict(begin_ns=a-start, span_ns=b-a,
                  completions=bisect_left(marks,b)-bisect_left(marks,a),
                  rx_entries=count(a,b)) for a,owner,b in early if owner]
    large = [dict(block=i+2, elapsed_ns=t, ready_ns=ready_by_gap[i], sleep_ns=blocked_by_gap[i],
                  net_rx_ns=net_by_gap[i], net_rx_entries=count(marks[i],marks[i+1]))
             for i,t in enumerate(rx['gaps_ns']) if t>=LO]
    delta = {name:hr.delta(*item[name]) for name in ('cpu','nas','mac','sender')}
    ans = dict(header=h, original_trace_sha256=item['trace']['original_sha256'],
               reduced_trace_sha256=item['trace']['sha256'], control_blocks=item['control'],
               mib=rx['mib'], payload_verified=rx['verified'], first64_ns=start, last64_ns=end,
               clock_reads=identity['clock_reads'], inferred_tid=tid, frame_delta=delta,
               app=histogram(rx['gaps_ns']), large_app=large, net_rx=histogram(a['duration_ns'] for a in acts),
               net_rx_gaps=histogram(b-a for a,b in net_gaps), scheduler=sched,
               states_preempt=dict(Counter(f'{s}_{p}' for s,p in switches)),
               preliminary=histogram(b-a for a,_,b in early),
               preliminary_without_rx=sum(not count(a,b) for a,_,b in early),
               preliminary_from_current=false, ready=histogram(c-w for a,w,c in waits),
               sleep=histogram(w-a for a,w,c in waits),
               ready_overlaps_net_rx_ns=overlap([(w,c) for a,w,c in waits]),
               sleep_overlaps_net_rx_ns=overlap([(a,w) for a,w,c in waits]),
               large_ready=ready, distinct_ready_blocks=len({r['block'] for r in ready}),
               ge_1600us_gaps_with_no_net_rx=sum(not g['net_rx_entries'] for g in large),
               max_silence_per_long_wait=histogram(r['max_silent_ns'] for r in ready),
               ready_cover_ns=sum(r['wait_ns'] for r in ready),
               ready_cover_net_rx_ns=sum(r['rx_span_ns'] for r in ready))
    if h['mask'] & 256:
        full = events.net_rx_actions(rows)
        ans['s9'] = dict(full=poll_summary(full), between_marks=poll_summary(links),
                         rx_irq_entry_to_next_poll_full=delay_to_poll(events, rows, full))
    return ans


def f25(root, private):
    folder = root/F25
    src = {p:sha(folder/p) for p in ('manifest.json','observed.json','poll.json')}
    check(src['poll.json']=='82a14fc7b0b87c3c12f8cd8aa975606808e943a7e9a399d812d0dad8a42c1393' and
          src['observed.json']=='59f4a832bb27a9042e57762107e0333028024cae797bb4a1f919b8b8b47d75d1',
          'F2.5 export')
    w = json.loads((folder/'observed.json').read_text())['windows'][6]
    p = json.loads((folder/'poll.json').read_text())
    check(w['index']==7 and w['status']=='complete' and w['case']=='rx-single' and
          w['phase']=='t0-f25' and w['f25']['metadata']['lost']==0, 'F2.5 window')
    if private:
        sys.path.insert(0,str(SIM/'qk01'))
        try:
            from eth06.t0_85.report85 import detail
            from eth06.f25.clock.decode_v2 import headers
        finally:
            sys.path.pop(0)
        base = private/'eth-06/b/vendor85'
        folder = base/w['alias']/(w['alias']+'-t0-f25-rx-single')/'capture'
        raw, head = folder/'bank2.bin', folder/'events.txt'
        check(sha(raw)==w['f25']['stream_sha256'] and sha(head)==w['f25']['page_sha256'],
              'private F2.5')
        h, = headers(head.read_bytes())
        check(h==w['f25']['metadata'] and
              json.loads(json.dumps(detail(h,raw.read_bytes())))==p, 'F2.5 independent replay')
    return dict(pins=src, commit='174e382cbf3305e5209a7a50b2ece8ae50df22e4',
                metrics=w['metrics'], f25=w['f25'], summary=p,
                max_work=max(int(k) for k in p['work_done_histogram']))


def ring(duration_ns, initial, period_ns, service, lag=False, phase_ns=0):
    """Toy conservation on [0,duration). Each synthetic slot ends before a tied arrival."""
    check(0<=initial<=128 and duration_ns>0 and period_ns>phase_ns>=0 and 0<=service<=64,
          'ring geometry')
    backlog, debt, peak = initial, 0, initial
    lost = accepted = served = refilled = 0
    due = 250000
    for arrival in range(phase_ns,duration_ns,period_ns):
        while due<=arrival:
            n = min(backlog,service)
            backlog -= n
            served += n
            restored = debt if lag else n
            debt += n-restored
            refilled += restored
            due += 250000
        if backlog+debt==128:
            lost += 1
        else:
            backlog += 1
            accepted += 1
            peak = max(peak, backlog+debt)
    check(initial+accepted==served+backlog==refilled+debt+backlog, 'descriptor balance')
    return dict(arrivals=accepted+lost, losses=lost, peak_unavailable=peak)


def build(candidate, private=None):
    hr, tools = hr_module(candidate)
    base = candidate/HR
    ge = base/'ge0.json'
    check(sha(ge)==GE0_PIN, 'GE0 archive')
    turns = json.loads(ge.read_bytes())['turns']
    names = ('ge0-cadence-02','ge0-01')
    if private:
        root = private/'hr-softirq-01'
        roles = json.loads((root/'a/private-roles.json').read_text())
        for name in names:
            exported = hr.export(root/'b'/('hr-softirq-01-'+name), roles.get(name,{}))
            check(exported==turns[name], 'private GE0 mismatch')
    long, pilot = (turns[n] for n in names)
    check(long['complete'] and not long['stderr'] and pilot['stderr'] and not pilot['complete'],
          'eligibility')
    main = [cadence(hr,long['doses'][k]) for k in (1,4)]
    check([x['control_blocks'] for x in main]==[16,13] and
          all(x['mib']==256 and x['header']['mask']==704 for x in main), 'cadence')
    lab = cadence(hr,pilot['doses'][1])
    check(lab['header']['mask']==963 and lab['mib']==16, 'pilot')
    sources = dict(commit='5480f2df7bf740cf94ca026d4cc342d2dc2d3058', ge0=GE0_PIN,
                   method=sha(base/'method.txt'), tools=tools)
    for name in names:
        sources[name]={k:v for k,v in turns[name]['inputs'].items()
                       if k in ('result.json','independent-post.json') or k.endswith('.rx.json')}
    hypotheses = [dict(initial=q, period_ns=t, service=svc, refill_lag_slots=int(lag),
                       phases=[ring(1800000,q,t,svc,lag,phase) for phase in (0,t-1)])
                  for q in (0,64,112) for t in (12304,49216)
                  for svc,lag in ((0,False),(8,False),(32,False),(32,True))]
    return dict(schema='tcp-credit-03-ge0-v1', ge0_sources=sources, cadence=main,
                pilot_excluded=lab, eth06=f25(SIM.parents[1],private),
                hypothetical=dict(duration_ns=1800000, slot_ns=250000, capacity=128, scenarios=hypotheses))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('candidate',type=Path,help='checkout with HR-SOFTIRQ-01 tools & v2/ge0.json')
    cli.add_argument('--private',type=Path,help='optional out/lab-results for full raw cross-check')
    args = cli.parse_args()
    print(json.dumps(build(args.candidate.resolve(),args.private),sort_keys=True,indent=2))
