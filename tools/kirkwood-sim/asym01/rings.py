"""RX capacity sensitivity. ns, bytes, fixed offered traces. Offline."""
import hashlib
import json
from pathlib import Path
import reserve

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[2]/'wiki/docs/testing/evidence/asym01-crediti/v1/reserve.json'
SIZES = (128, 160, 192, 208, 240, 256, 272)
# Stress prices, not calibrated speedups. First two adjustments in ns per event.
PROFILES = {'native': (0, 0, 'H3'), 'ack': (500, 0, 'H3'),
            'data': (0, -250, 'H3'), 'both': (500, -250, 'H3'),
            'early32': (0, 0, 'E32'), 'both_early32': (500, -250, 'E32')}


def main():
    old = json.loads(OLD.read_bytes())
    cases = {}
    for key in old['required']:
        every, gap, phase, stall = map(int, key.split('-'))
        trace = reserve.train(gap, phase, every)
        arrivals = [t for t,k in trace if k != 'tx']
        cases[key] = trace, stall, arrivals
    reserve.need(len(cases) == 30 and max(old['required'].values()) == 251)
    results = {}
    for n in SIZES:
        lag = sorted(a[i]-a[i-n] for _,_,a in cases.values() for i in range(n,len(a)))
        row = dict(desc_B=16*n, pointers_B=4*n, delta_B=(n-128)*2036,
                   index_gap_ns=[lag[0],lag[len(lag)//2],lag[-1]], experiments={})
        for name,(ack,data,policy) in PROFILES.items():
            if name != 'native' and n not in (128,160,256):
                continue
            for price in ((0,100,250,500,1000) if name=='native' else (0,500)):
                # Price of a changed working set relative to RX128. Apply per
                # arrival exactly once, no artificial cost on the baseline.
                if price and n==128:
                    continue
                tag = f'{name}+{price}'
                ok, lost, paired = {}, {}, []
                for key,(trace,stall,_) in cases.items():
                    r = reserve.run(trace,stall,n,policy,saving=ack-price,data_extra=data+price)
                    ref = old['sensitivity'][key]['H3-128']
                    if not price and name=='native' and n in reserve.RINGS:
                        reserve.need(r==old['sensitivity'][key][f'H3-{n}'])
                    if 'free' not in r:
                        lost[key] = r['first_overrun_ns']
                        continue
                    ok[key] = r
                    if 'free' in ref:
                        paired.append((r,ref))
                def delta(field):
                    d = [field(a)-field(b) for a,b in paired]
                    return [round(f(d),3) for f in (min,max)] if d else None
                row['experiments'][tag] = dict(
                    complete=len(ok), paired=len(paired), overrun_ns=lost,
                    min_free=min((r['free'] for r in ok.values()),default=None),
                    delta_mean_rx_ns=delta(lambda r:r['rx']['mean']),
                    delta_p95_rx_ns=delta(lambda r:r['rx']['p95']),
                    delta_p99_ack_ns=delta(lambda r:r['ack']['p99']),
                    delta_max_tx_ns=delta(lambda r:r['max_tx']),
                    delta_max_poll_ns=delta(lambda r:r['max_poll']),
                    delta_end_ns=delta(lambda r:r['end']),
                    delta_cpu_ns_per_data_MiB=delta(lambda r:r['cpu']*1048576/(512*1448)))
        results[n] = row
    reserve.need(results[208]['experiments']['native+0']['complete']==29)
    return dict(reference_sha256=hashlib.sha256(OLD.read_bytes()).hexdigest(),
                profiles=PROFILES, sizes=results)


if __name__ == '__main__':
    print(json.dumps(main(), sort_keys=True, indent=2))
