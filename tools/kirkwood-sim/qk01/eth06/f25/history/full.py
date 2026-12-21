"""F2.5 complete windows. No call to a guest, live capture or network."""
from collections import Counter
import argparse
import json
from hashlib import sha256
from pathlib import Path
from extract import check, PERF

SOURCES = 'ac1928f2752040fa336237caffe82f464e8d3fce67fd66f59e3be47a91311776'
COEXIST = 'a8693d21d7f11cd389b5ad05e808d77944b5201031e623a2d46a2257c3cbc1e3'
HISTORY = 'c95fc1aaa3260f2afdede456de894add9471e85719f97bb38f4b4334e2f165ca'
CAP = (32768, 65536, 131072, 262144, 524288)
POLL_CAP = 32768
SAMPLES = (8, 8, 8, 8, 8, 8, 1)
# TX data grouping, polls/IRQ, pre-GRO RX multiplier, IRQ multiplier.
MODELS = {'gso16':(16, 1, 1, 1), 'gso4':(4, 2, 1, 1), 'plain':(1, 2, 1, 1),
          'whole_guard':(1, 2, 1, 1), 'dense':(1, 4, 2, 1), 'stress':(1, 4, 2, 2), 'poll_overflow':(1, 6, 2, 2)}


def read(path, expected):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == expected, path.name)
    return json.loads(data)


def inputs(base):
    data = read(Path(__file__).with_name('sources.json'), SOURCES)
    perf = read(base/'app-standby-v2/perf-result.json', PERF)
    old = read(base/'read-pairs-v1/input.json', HISTORY)
    standby = read(base/'standby-split-v1/coexist.json', COEXIST)
    rows = data['windows']
    check(data['perf_sha256'] == PERF and data['fit_allowed'] is False, 'origin')
    check(len(rows) == len({x['id'] for x in rows}) == len({x['trace_sha256'] for x in rows}) == 28, 'ids')
    for i, (w, ref) in enumerate(zip(rows, perf['flows'], strict=True)):
        check(ref['id'] == w['id'] and ref['trace_sha256'] == w['trace_sha256'] and
              ref['endpoints_sha256'] == w['endpoint_sha256'], 'identity')
        for side in ('nas', 'pc'):
            check(all(ref[side][k] == v for k,v in w['tcp'][side].items() if k in ref[side]), side)
        if i < 25:
            rec, = [r for r in old['rows'] if r['hashes']['csv'] == w['trace_sha256']]
            sinks, end = rec['sink'], rec['duration_ns']
            check(rec['hashes']['endpoints'] == w['endpoint_sha256'], 'old endpoints')
        else:
            rec = standby['off' if i == 25 else 'on'] if i < 27 else perf['reference']
            check(rec['manifest'] == w['manifest_sha256'], 'standby manifest')
            sinks = rec['client_sink_end_ns'] if i < 27 else rec['client_end_ns']['sink']
            end = rec['get_ns']
            for side in ('nas', 'pc'):
                delta = rec['tx'][side]['delta'] if i < 27 else rec['tcp_delta'][side]
                check(all(delta[k] == v for k,v in w['tcp'][side].items()), 'standby TCP')
        check(w['sink_ns'] == sinks and w['client_end_ns'] == end, 'clock')
    return rows


def margin(n):
    return (5*n+3)//4


def space(caps):
    check(len(caps) in (1, 2) and all(c in CAP for c in caps) and sum(caps) <= 524288, 'capacity')
    return sum(caps)*32 + POLL_CAP*184*len(caps)


def irq_bounds(w):
    rows = w['irq_send_reply_ns_cumulative']
    check(rows[0][1] < 0 and rows[-1][0] > w['client_end_ns'] and rows[0][2] == 0, 'bracket')
    inside = [v for a,b,v in rows if a >= 0 and b <= w['client_end_ns']]
    cs = w['irq_uptime_cs']
    peak = max((b[2]-a[2])*100/(v-u)
               for a,b,u,v in zip(rows[:-1], rows[1:], cs[:-1], cs[1:], strict=True))
    return dict(inner=inside[-1]-inside[0] if len(inside)>1 else None,
                outer=rows[-1][2], observed_interval_peak_per_s=round(peak, 3))


def counts(w, model):
    gso, ratio, rx_weight, irq_weight = MODELS[model]
    t = w['tcp']['nas']
    irq = irq_bounds(w)['outer'] * irq_weight
    if model == 'whole_guard':
        irq = w['whole_guard']['delta']
    polls = irq*ratio
    # data_segs_out already includes retransmitted data; no second TX charge.
    tx = (t['data_segs_out']+gso-1)//gso + t['segs_out']-t['data_segs_out']
    rx = t['segs_in']*rx_weight
    hooks = 2*t['total_retrans']
    events = irq+2*polls+rx+tx+hooks
    return dict(irq=irq, polls=polls, rx=rx, tx=tx, hooks=hooks, events=events,
                written_B=events*32+polls*184, reserve_events=margin(events), reserve_polls=margin(polls))


def writes(row, capacity):
    # No automatic trigger, capture active for entire modeled load.
    space([capacity])
    retained = min(capacity,row['events'])*32+min(POLL_CAP,row['polls'])*184
    return dict(linear_B=retained, circular_B=row['written_B'],
                events_lost=max(0,row['events']-capacity), polls_lost=max(0,row['polls']-POLL_CAP))


def timeline(w, model, wave):
    """Integer counts at hypothetical timestamps, never a reconstructed trace."""
    check(model != 'whole_guard', 'no placement outside bracket')
    counts_here = counts(w, model)
    net = sum(counts_here[k] for k in ('rx', 'tx', 'hooks'))
    times = Counter()
    # Charge all IRQ and poll work at the upper time edge of each guardian reply.
    cuts = w['irq_send_reply_ns_cumulative']
    factor = MODELS[model][3]*(1+2*MODELS[model][1])
    for a,b in zip(cuts,cuts[1:]):
        times[b[1]] += (b[2]-a[2])*factor
    # Charge all demand at the early or late end of each API interval.
    check(wave in ('submit','recv'), 'placement')
    marks = list(zip(w[wave+'_ns'], SAMPLES, strict=True))
    weight = 0
    for at, part in marks:
        times[at] += net*(weight+part)//49 - net*weight//49
        weight += part
    check(sum(times.values()) == counts_here['events'], 'conservation')
    return times


def peak(times, span_ns):
    items = sorted(times.items())
    best = load = first = 0
    for t,n in items:
        load += n
        while items[first][0]+span_ns <= t:
            load -= items[first][1]
            first += 1
        best = max(best, load)
    return best


def overflow_ns(times, capacity):
    n = 0
    for t,count in sorted(times.items()):
        n += count
        if n > capacity:
            return t
    return None


def schedule(w, model, wave):
    a = timeline(w, model, wave)
    staggered = a+Counter({t+50_000_000:n for t,n in a.items()})
    return dict(first_excess_ns={k:overflow_ns(a, k) for k in CAP},
                peak_events_ms={ms:[peak(a,ms*10**6),2*peak(a,ms*10**6),peak(staggered,ms*10**6)]
                                for ms in (10, 60, 200)})


def check_caps(all_rows, caps):
    # Each item is a list of per-port loads. Spare slots cannot migrate.
    space(caps)
    exact = headroom = 0
    for loads in all_rows:
        check(len(loads) == len(caps), 'ports')
        exact += all(e <= c and p <= POLL_CAP for (e,p),c in zip(loads,caps))
        headroom += all(margin(e) <= c and margin(p) <= POLL_CAP for (e,p),c in zip(loads,caps))
    return [exact,headroom]


def loads(row, kind):
    e,p = row['events'],row['polls']
    if kind == 'one':
        return [(e,p)]
    if kind == 'mirror':
        return [(e,p),(e,p)]
    # Only redistribution at constant aggregate, not a TCP prediction.
    ratio = {'equal':2,'skew':4}[kind]
    return [(e-e//ratio,p-p//ratio),(e//ratio,p//ratio)]


def report(rows):
    out = {'schema':'eth06-f25-full-v1', 'authorizes_load':False, 'fit_allowed':False,
           'inputs':[SOURCES, PERF, HISTORY, COEXIST], 'models':MODELS,
           'memory_B':{'single':{n:space([n]) for n in CAP},'dual':{n:space([n,n]) for n in CAP[:-1]}},
           'per_id':{}, 'summary':{}}
    for w in rows:
        out['per_id'][w['id']] = dict(irq=irq_bounds(w),
            modes={m:counts(w,m) for m in MODELS},
            placement={mode:{wave:schedule(w,mode,wave) for wave in ('submit','recv')}
                       for mode in ('plain','stress')})
    for model in MODELS:
        part = [r['modes'][model] for r in out['per_id'].values()]
        sizes = {}
        for kind in ('one','mirror','equal','skew'):
            demand = [loads(x, kind) for x in part]
            sizes[kind] = {k:check_caps(demand,[k]*len(demand[0]))
                           for k in (CAP if kind=='one' else CAP[:-1])}
        sizes['asymmetric'] = check_caps([loads(x,'mirror') for x in part], [131072,65536])
        worst = {}
        for cap in CAP:
            charges = [writes(row,cap) for row in part]
            worst[cap] = {k:max(c[k] for c in charges) for k in charges[0]}
        out['summary'][model] = dict(by_bank=sizes, maximum_by_port=worst,
                                     maximum={k:max(x[k] for x in part) for k in part[0]})
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence',type=Path)
    print(json.dumps(report(inputs(parser.parse_args().evidence)),sort_keys=True,indent=2))
