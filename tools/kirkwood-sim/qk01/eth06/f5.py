# SPDX-License-Identifier: GPL-3.0-or-later
"""ETH-06 F5. Offline one-session forecast and review, no fitting or networking.

From qk01 use python3 -B -m eth06.f5 protocol.json to emit the freeze.
Add --review anonymous.json --sha256 HASH to evaluate a sealed projection.
The custodian checks provenance, original F1 receipts and single use externally.
"""
import argparse
from pathlib import Path
from statistics import median

from calibration import fields, sha, summarize
from eth06 import geometry, segmentation
from eth06.analysis import MIB, checked, require, verified
from k6.common import canonical, decode, digest

SESSION = 'eth06-f5-r1'
PROTOCOL = 'f76e446a62688b56c25b7b22c6d48a68939241560a981f09298d1773bd34a219'
REFERENCE = '137fbdca1705ea9991f67b50dc5abed68b7887c1422d8ce8096a3f57d5b41076'
RATES = (4, 8, 8, 4, 4, 8)
AMOUNT, MSS = 32, 1448
MODELS = ('driver8', 'driver32', 'stack')
WINDOWS = [dict(id=f'{SESSION}-{i:02d}', rate_MiB_s=r) for i, r in enumerate(RATES, 1)]
NS = 10**9
UNKNOWN = ('poll', 'latency_distribution', 'throughput_capacity', 'pauses',
           'p95', 'retransmission_cause', 'cross_port', 'mapped_dma', 'skb_path')


def file_digest(obj):
    return digest(canonical(obj) + b'\n')


def freeze():
    sim = segmentation.forecast()
    require(file_digest(sim) == REFERENCE, 'frozen simulation drift')
    counts = dict(continuous=geometry.hypothesis(AMOUNT*MIB, MSS)['segments'])
    offers = {}
    for rate in (4, 8):
        plan = geometry.predict('64', rate, AMOUNT, MSS)
        counts['burst'] = plan['releases'] * plan['per_write']['segments']
        scenarios = {}
        for case in sim['cases']:
            if case['rate_MiB_s'] != rate:
                continue
            scaled = {}
            for name in MODELS:
                v = case['variants'][name]
                k, tail = divmod(AMOUNT*MIB, v['delivered_B'])
                require(not tail and v['drain_ns'] == 0 and k*v['segments'] == counts['burst'],
                        'not a complete burst multiple')
                scaled[name] = {field+'_per_MiB': v[field]*k/AMOUNT
                                for field in ('irq', 'tx_frames', 'tx_skb', 'busy_ns')}
            require(not scenarios or scaled == scenarios, 'horizon dependence')
            scenarios = scaled
        offers[str(rate)] = dict(interval_ns=plan['period_ns'], scenarios=scenarios,
                                 segments_s={k:v*rate/AMOUNT for k,v in counts.items()})
    return dict(schema='eth06-f5-v1', session_id=SESSION, windows=WINDOWS, protocol_sha256=PROTOCOL,
                simulation_sha256=REFERENCE, config_sha256=sim['config_sha256'], seed=sim['seed'],
                sim_commit='9b3edbd842eadf7cb732e5589989747c0eedc2dc', fit_allowed=False,
                amount_MiB=AMOUNT, endpoint_snd_mss_B=MSS, write_B=segmentation.BURST,
                segments=counts, by_rate=offers, promotion=False,
                unknown={k:None for k in UNKNOWN})


def project(row, irq=None):
    """Minimize a checked transport.reduce_pair row. Do not copy any endpoint IDs."""
    require(row['fit_allowed'] is False and row['source']=='ge0' and row['target']=='ryzen'
            and row['MiB']==AMOUNT, 'F1 profile')
    obs, tx = row['transport'], row['tx']
    require(obs['window_id']==row['id'], 'socket identity')
    d = obs['sender']['delta']
    mac = row.get('mac') or {}
    return dict(id=row['id'], rate_MiB_s=row['rate_MiB_s'], status='complete',
                acked_B=d['bytes_acked'], received_B=obs['receiver']['delta']['bytes_received'],
                endpoint_mss=[e['snd_mss'] for e in obs['sender']['ends']],
                out=d['data_segs_out'], retrans=d['total_retrans'], rate_match=row['rate_match'],
                headroom=row['headroom'], body_ns=tx['progress_ns'][-1],
                first_ns=tx['start_to_first_block_ns'], drain_ns=tx['drain_ns'],
                pre_ns=tx['pre_upper_ns'], post_ns=tx['post_upper_ns'],
                ticks=tx['ticks'], tick_ns=int(tx['tick_ns']), irq=irq,
                tx_frames=mac.get('good_frames_sent'), tx_skb=mac.get('tx_packets'))


def error(pred, obs):
    if obs is None:
        return None
    d = pred-obs
    return dict(signed=d, absolute=abs(d), absolute_pct=100*abs(d)/obs if obs>=1 else None)


def measure(row, plan):
    rate = row['rate_MiB_s']
    out = dict(id=row['id'], rate_MiB_s=rate, masked=[], per_MiB=None, segments_s=None,
               range_s=None, exact=None, inside_geometry_range=None)
    if row['status'] in ('interrupted', 'unstarted', 'invalid'):
        fields(row, ('id', 'rate_MiB_s', 'status'))
        out['masked'].append(row['status'])
        return out
    fields(row, 'id rate_MiB_s status acked_B received_B endpoint_mss out retrans rate_match headroom body_ns first_ns drain_ns pre_ns post_ns ticks tick_ns irq tx_frames tx_skb'.split())
    require(row['status']=='complete', 'unknown status')
    for key in ('out', 'retrans', 'acked_B', 'received_B', 'irq', 'tx_frames', 'tx_skb'):
        checked(row[key])
    for key in ('rate_match', 'headroom'):
        if row[key] is not True:
            out['masked'].append(key)
    if not (row['acked_B']==row['received_B']==AMOUNT*MIB):
        out['masked'].append('payload')
    if row['endpoint_mss'] != [MSS,MSS]:
        out['masked'].append('endpoint_mss')
    body = checked(row['body_ns'])
    if body is not None and (not body or abs((AMOUNT*MIB-segmentation.BURST)*NS/
                                             (body*MIB*rate)-1) > .05):
        out['masked'].append('tx_body_rate')
    if not row['out']:
        out['masked'].append('no_sender_counter')
    if out['masked']:
        return out
    n, repeats = row['out'], row['retrans']
    require(repeats is None or repeats <= n, 'retransmission count')
    counts = plan['segments']
    per = n/AMOUNT
    out.update(per_MiB=per, retrans=repeats,
               exact={k:v==n for k,v in counts.items()},
               inside_geometry_range=min(counts.values())<=n<=max(counts.values()),
               errors_per_MiB={k:error(v/AMOUNT, per) for k,v in counts.items()},
               corrected_errors_per_MiB={k:error(v/AMOUNT, None if repeats is None else
                                                   (n-repeats)/AMOUNT) for k,v in counts.items()})
    times = [checked(row[k+'_ns']) for k in ('body', 'first', 'drain', 'pre', 'post')]
    profile = plan['by_rate'][str(rate)]
    if None not in times:
        body, first, drain, pre, post = times
        require(body > 0 and post >= drain, 'local bounds')
        point = n*NS/(first+body+drain)
        out.update(segments_s=point, range_s=[n*NS/(pre+first+body+post), n*NS/body],
                   errors_s={k:error(v, point) for k,v in profile['segments_s'].items()})
    else:
        out['masked'].append('tx_time')
    scale = {}
    for key in ('irq', 'tx_frames', 'tx_skb'):
        if row[key] is None:
            out['masked'].append(key)
        scale[key+'_per_MiB'] = None if row[key] is None else row[key]/AMOUNT
    scale['busy_ns_per_MiB'] = None
    ticks, tick = row['ticks'], row['tick_ns']
    if ticks is None or tick is None:
        out['masked'].append('ticks')
    else:
        require(tick == 10_000_000 and len(ticks)==8 and
                all(checked(v) is not None for v in ticks), 'NAS tick domain')
        busy = tick*sum(ticks[i] for i in (0,1,2,5,6))
        scale['busy_ns_per_MiB'] = busy/AMOUNT
        if None not in times:
            out['busy_stress_ns_per_MiB'] = [max(0,busy-10*tick-pre-post)/AMOUNT,
                                             (busy+10*tick)/AMOUNT]
    out['scale_only'] = scale
    out['scale_errors'] = {name:{k:error(p[k],v) for k,v in scale.items()}
                           for name,p in profile['scenarios'].items()}
    return out


def rank(pair):
    slow, fast = sorted(pair, key=lambda x:x['rate_MiB_s'])
    if any(x['range_s'] is None for x in pair):
        return 'missing'
    if slow['range_s'][1] < fast['range_s'][0]:
        return 'same'
    if fast['range_s'][1] < slow['range_s'][0]:
        return 'inversion'
    return 'overlap'


def group(rows, counts, rate):
    sample = [x for x in rows if x['rate_MiB_s']==rate]
    cases = [dict(id=x['id'], subsystem='TCP', workload=f'GE0-TX-{rate}',
                  metric='data_segs_out', unit='segments/MiB', boundary='socket', clock='counter')
             for x in sample]
    observed = {x['id']:x['per_MiB'] for x in sample}
    # qk-cal-v1 has a third slot for a proposal. No proposed model or fit here.
    base = dict(simple=counts['continuous']/AMOUNT, current=counts['burst']/AMOUNT)
    stats, = summarize(dict(cases=cases, split='reserve'), observed,
                       {i:dict(base, proposed=base['current']) for i in observed})
    valid = [x for x in sample if x['per_MiB'] is not None]
    series = [x['per_MiB'] for x in valid]
    result = dict(total=len(sample), scored=len(valid), summary={}, closer='insufficient',
                  inside=sum(x['inside_geometry_range'] for x in valid))
    if not series:
        return result
    result.update(min=min(series), median=median(series), max=max(series),
                  spread=max(series)-min(series))
    for model, tag in [('continuous','simple'), ('burst','current')]:
        errors = [x['errors_per_MiB'][model]['absolute_pct'] for x in valid]
        rel = [v for v in errors if v is not None]
        result['summary'][model] = dict(stats[tag], relative_n=len(rel),
                                        mape_pct=sum(rel)/len(rel) if rel else None,
                                        exact=sum(x['exact'][model] for x in valid))
    if len(valid)==len(sample):
        result['closer'] = 'mixed'
        for a,b in [('burst','continuous'),('continuous','burst')]:
            if (result['summary'][a]['mae'] < result['summary'][b]['mae'] and
                    all(x['errors_per_MiB'][a]['absolute'] < x['errors_per_MiB'][b]['absolute']
                        for x in valid)):
                result['closer'] = a
    return result


def review(data, plan):
    fields(data, ('session_id','source_kind','manifest_sha256','forecast_sha256','fit_allowed',
                  'boot_vs_development','scope_verified','rows'))
    require(data['session_id']==SESSION and data['fit_allowed'] is False
            and data['forecast_sha256']==file_digest(plan) and data['scope_verified'] is True,
            'reserve identity')
    require(data['boot_vs_development'] in ('same','different','unknown'), 'boot')
    require(data['source_kind'] in ('physical','synthetic'), 'source')
    sha(data['manifest_sha256'])
    rows = []
    for row, spec in zip(data['rows'], WINDOWS, strict=True):
        require(row['id']==spec['id'] and checked(row['rate_MiB_s'])==spec['rate_MiB_s'],
                'wrong order')
        rows.append(measure(row,plan))
    groups = {str(r):group(rows,plan['segments'],r) for r in (4,8)}
    choices = {g['closer'] for g in groups.values()}
    verdict = ('insufficient' if 'insufficient' in choices else
               next(iter(choices)) if len(choices)==1 else 'mixed')
    return dict({k:v for k,v in data.items() if k!='rows'}, schema='eth06-f5-review-v1',
                rows=rows, by_rate=groups, geometry_only=verdict,
                order_per_MiB='forecast_tie', order_s=[rank(rows[i:i+2]) for i in (0,2,4)],
                order_s_conditional_on_offered_rate=True, promotion=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('protocol', type=Path)
    parser.add_argument('--review', type=Path)
    parser.add_argument('--sha256')
    args = parser.parse_args()
    verified(args.protocol, PROTOCOL)
    plan = freeze()
    require(bool(args.sha256)==bool(args.review), 'review digest required')
    if args.review:
        plan = review(decode(verified(args.review,args.sha256)),plan)
        plan['projection_sha256'] = args.sha256
    print(canonical(plan).decode())


if __name__ == '__main__':
    main()
