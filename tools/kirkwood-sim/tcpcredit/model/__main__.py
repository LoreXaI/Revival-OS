# SPDX-License-Identifier: GPL-3.0-or-later
"""One physical scale check, paired hypotheses and reserved stress controls."""
import argparse
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
from sim07.network import cost, MSS
from .loop import FRAME, MIB, MS, WRITE, Case, check, run

WIKI = Path(__file__).resolve().parents[4]/'wiki/docs/testing/evidence'
PINS = {'h3-timing/v1/receive.json': '53577c160510cc1a36147c42ef4a5ff350ff59066f08fee2ef535a720bf4a17a',
        'sim09/rc2-v1/idle.json': '45cef1b5e7247c257ec022d589bb0202ce24172213d0d26b06089d1e7a03b281'}
REF = ('REF', 0)
DYNAMIC = [('C1',64), ('C2',64), ('C1',128), ('C2',128)]
INITIAL = [('I',n) for n in (8,16,32)] + [('W',n) for n in (64,128,192,256,512)]
FIXED = [('S',64), ('R',64), ('R',128)]
PAIRS = [
    Case('regular'),
    Case('pulse',block_us=650),
    Case('pause',pause_ms=12),
    Case('deficit',slow=7500),
    Case('dirty',read_extra=8000),
    Case('full',full=True),
    Case('dual',flows=2,block_us=580),
    Case('longer_path',delay_us=350),
]
RESERVE = [
    Case('holdout',flows=2,delay_us=300,ack_hold_us=2200,read_extra=5000,block_us=460),
    Case('loss',holes=1),
    Case('group',holes=4,reordered=True),
    Case('overload',block_us=1800),
    Case('stale',stale=True,pause_ms=12),
    Case('defer',pause_ms=12,defer_us=40000),
]


def read(path):
    data = (WIKI/path).read_bytes()
    check(sha256(data).hexdigest()==PINS[path], 'source '+path)
    return json.loads(data)


def costs():
    data = read('h3-timing/v1/receive.json')['ge0']
    rc2 = read('sim09/rc2-v1/idle.json')
    net = cost('rx', MIB, variant='high')
    # No addition of NET_RX to process time. Partition a single envelope.
    packet = round((net.tcp_us + net.napi_us)*1000/net.segments)
    poll = round(net.irq_us*1000/net.irqs)
    prices = dict(network=round(packet*MIB/MSS), packet_ns=packet, poll_ns=poll)
    for i, mode in [(0,'copy'), (2,'full')]:
        row = data[f'supervise-event/{i}']
        check(row['mode'] == mode and not row['excluded'] and row['mib']==256, 'RX source')
        prices[mode] = round(row['process_ms_MiB']*MS)
    return prices, data, {view:w['busy_pct'] for view,w in rc2['views'].items()}


def label(a):
    return a[0]+('_'+str(a[1]) if a[1] else '')


def paired(case, actions, prices):
    variants = [REF,*actions]
    # The second set traverses variants in the opposite order, not a second fit.
    rounds = [{label(a):run(replace(case,phase_us=p),a,prices) for a in order}
              for p,order in [(0,variants),(193,variants[::-1])]]
    fields = ['sensitive_p99_ns','sensitive_max_ns','done_ns','reader_p99_ns']
    eps = {k:max(2*FRAME, abs(rounds[0]['REF'][k]-rounds[1]['REF'][k])) for k in fields}
    def passed(r):
        for d in rounds:
            q, base = d[r], d['REF']
            if q[fields[0]] >= base[fields[0]]-eps[fields[0]]:
                return False
            if any(q[k] > base[k]+eps[k] for k in fields[1:]):
                return False
            if q['drops'] > base['drops']:
                return False
        return True
    return dict(case=asdict(case), rounds=rounds, sensitivity_ns=eps,
                pass_both=[label(a) for a in actions if passed(label(a))])


def evaluate():
    prices,data,idle = costs()
    result = dict(costs=prices, sources=PINS, rc2_idle_pct_context_only=idle, scale={},
                  initial={}, comparisons={}, reserve={}, synthetic=True, fitted=False)
    for i, mode in [(0,'copy'), (2,'full')]:
        row = data[f'supervise-event/{i}']
        model = run(Case(mode,full=bool(i),dose=256*MIB,warm=False,queries=False), REF, prices)
        result['scale'][mode] = dict(measured_MiB_s=row['delivered_MiB_s'],
            measured_p99_ns=row['p99_ns'], model_MiB_s=model['throughput_MiB_s'],
            model_p99_ns=model['reader_p99_ns'])
    for c in (Case('cold',warm=False), Case('short',warm=False,dose=WRITE),
              Case('warm'), Case('cold_slow',warm=False,delay_us=350,rewrite=False)):
        actions = [REF,*INITIAL] + (FIXED if c.warm else [])
        result['initial'][c.name] = {label(a):run(c,a,prices) for a in actions}
    for key,cases in [('comparisons',PAIRS), ('reserve',RESERVE)]:
        for c in cases:
            actions = DYNAMIC + (FIXED if c.name in ('regular','pause','deficit') else [])
            result[key][c.name] = paired(c,actions,prices)
    return result


def summary(data):
    headings = ('throughput_MiB_s','reader_p99_ns','sensitive_p99_ns','sensitive_max_ns','drops')
    def fields(r):
        f = r['flow'][0]
        return [r[k] for k in headings]+[f[k] for k in ('decision_ns','effect_ns','peak_queue_bytes')]
    results = {k:data[k] for k in ('sources','costs','scale','rc2_idle_pct_context_only','synthetic','fitted')}
    results['columns'] = [*headings,'socket0_decision_ns','socket0_effect_ns','socket0_peak_queue_bytes']
    for group in ('comparisons','reserve'):
        results[group] = {c:dict(pass_both=d['pass_both'],
            phase0={k:fields(v) for k,v in sorted(d['rounds'][0].items())})
            for c,d in data[group].items()}
    results['opening_columns'] = ['syn_B','first_flight_B','first_MiB_ns','done_ns']
    results['opening'] = {key:{k:[v['flow'][0][f] for f in results['opening_columns'][:3]]+[v['done_ns']]
                               for k,v in phase.items()} for key,phase in data['initial'].items()}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    args.out.mkdir()
    data = evaluate()
    for name,payload in [('model',data),('screen',summary(data))]:
        raw = json.dumps(payload, sort_keys=True, separators=(',',':'),allow_nan=False)+'\n'
        (args.out/(name+'.json')).write_text(raw)
        print(name,sha256(raw.encode()).hexdigest())


if __name__ == '__main__':
    main()
