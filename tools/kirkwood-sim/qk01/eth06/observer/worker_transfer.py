# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare one imputed TX contrast with the paired worker contrast. No fit."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median
from eth06.observer.cumulative import resume, session

WORKER = '1091cde8758b073a5c62196d28e3b812b155f2bcf82631f44b9c05a5e92b47f5'
SIM = 'a5ed9e9c6f18ca02a0396a08ec8672cefb4a0e47925bce8994e61e998b14f942'
ARMS = {'A':'stock', 'B':'direct'}


def check(test, why):
    if not test:
        raise ValueError(why)


def pinned(path, digest):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == digest, path.name)
    return data


def anchor(net, plan):
    medians = {}
    for size, trials in [('1',net[6:9]), ('8',net[9:])]:
        deltas = []
        for i in range(0,len(trials),3):
            values = {row['variant']:row['cpu_ns'] for row in trials[i:i+3]}
            deltas.append(values['stock']-values['direct'])
        check(deltas == plan['anchors']['direct_pairs_ns'][size], 'anchor')
        medians[size] = int(median(deltas))  # Frozen plan truncates before the sixfold expansion.
    result = int(6*medians['8']+medians['1'])
    check(result == 105065447, 'geometry')
    return result


def compare_model(rows, direct, plan, raw=False):
    by_key = {}
    for r in rows:
        key = tuple(r[k] for k in ('nfs','dashboard','disk','pressure','profile'))
        if raw:
            key += (r['phase'],)
        group = by_key.setdefault(key, {})
        check(r['arm'] not in group, 'duplicate cell')
        group[r['arm']] = r['result']['worker_ns'] if raw else int(r['worker_ns_p50'])
    check(len(by_key) == (576 if raw else 72), 'coverage')
    for key, group in by_key.items():
        check(set(group) == set(plan['arms']), 'missing arm')
        for arm in plan['arms']:
            if arm.startswith('0'):
                check(group[arm]-group['1'+arm[1:]] ==
                      direct*plan['scenarios'][key[4]]['direct_pct']//100, 'direct contrast')


def summarize(rows, continuation, worker, tcp, secondary, reference):
    replay = resume.complete(rows, continuation['sealed_prefix'], continuation['stop'])
    check(replay == worker and continuation['prefix_pairs'] == [1,2]
          and continuation['remaining_pairs'] == [3,4,5,6], 'prefix or reduction')
    arms = {'stock':[], 'direct':[]}
    for r, flow in zip(rows,tcp['rows'], strict=True):
        arm = ARMS[r['arm']]
        check((flow['pair'],flow['arm']) == (r['pair'],arm) and
              flow['endpoint_continuity'] and flow['worker_interval_covered'], 'flow pairing')
        arms[arm].append((session.measure(5, r['boundaries'], r['spans']),flow))
    result = {}
    for label,idx in [('all',range(6)), ('R2',range(2)), ('R3',range(2,6))]:
        part = dict(pair_ids=[i+1 for i in idx], worker={}, secondary_same_sessions={})
        for name in ('first','steady','cumulative'):
            values = {arm:[series[i][0][name]['worker_ms_per_get'] for i in idx]
                      for arm,series in arms.items()}
            savings = [a-b for a,b in zip(values['stock'],values['direct'])]
            check(savings == [replay['stock_minus_direct'][name]['ms_per_get'][i] for i in idx],
                  'effect')
            observed = mean(savings)
            residuals = [x-reference for x in savings]
            part['worker'][name] = dict(
                mean_ms_get={k:round(mean(v),6) for k,v in values.items()},
                saving_mean_ms_get=round(observed,6), saving_median_ms_get=median(savings),
                saving_mean_ms_mib=round(observed/49,9),
                observed_minus_anchor_mean_ms_get=round(mean(residuals),6),
                observed_minus_anchor_mean_ms_mib=round(mean(residuals)/49,9),
                observed_minus_anchor_range_ms_get=[round(f(residuals),6) for f in (min,max)],
                truncation_only_abs_lt_ms_get=40/arms['stock'][0][0][name]['count'])
        for arm,series in arms.items():
            spans = [series[i][0]['cumulative'] for i in idx]
            check([s['throughput_mib_s'] for s in spans] ==
                  [secondary['metrics']['throughput_mib_s'][arm]['raw'][i] for i in idx], 'rate')
            part['secondary_same_sessions'][arm] = dict(
                sessions=len(idx), useful_mib=len(idx)*245,
                throughput_session_mean_mib_s=round(mean(s['throughput_mib_s'] for s in spans),6),
                inter_get_sum_ns=sum(s['gap_ns'] for s in spans),
                cpu_global_wider_mean_ms_mib=round(mean(
                    secondary['metrics']['cpu_global_ms_per_mib'][arm]['raw'][i] for i in idx),6),
                tcp_totals={side:{key:sum(series[i][1][side][key] for i in idx)
                                  for key in ('total_retrans','bytes_retrans','total_rto','dsack_dups')}
                            for side in ('nas','pc')})
        result[label] = part
    return result


def replay(evidence, raw=None):
    w = evidence/'eth06/worker-five-v1'
    c = evidence/'eth06/combined-v1'
    mf = json.loads(pinned(w/'manifest.json',WORKER))
    base = json.loads(pinned(c/'manifest.json',SIM))
    check(not mf['fit_allowed'] and not base['fit_allowed'] and mf['promotion'] is None,'scope')
    for name in ('compact.py','session.py','resume.py','decision.py','deferred.py'):
        pinned(Path(session.__file__).with_name(name), mf['sources'][name]['sha256'])
    bundle = {k:json.loads(pinned(w/k,v)) for k,v in mf['attachments'].items()}
    plan = json.loads(pinned(c/'plan.json',base['attachments']['plan.json']))
    net = json.loads(pinned(evidence/'qk01/mem-v1/net.json',plan['input_pins']['net']))
    direct = anchor(net['rows'],plan)
    compare_model(csv.DictReader(pinned(c/'predictions.csv',base['attachments']['predictions.csv'])
                                .decode().splitlines()), direct, plan)
    if raw is not None:
        compare_model(map(json.loads,pinned(raw,base['sources']['grid_sha256']).splitlines()),
                      direct,plan,True)
    result = summarize(bundle['observations.json'],bundle['continuation.json'],bundle['worker.json'],
                       bundle['tcp.json'],bundle['secondary.json'],direct/10**6)
    return dict(schema='eth06-worker-transfer-v1',fit_allowed=False,score=None,promotion=None,
                global_decision=mf['app_v2'],new_samples=0,
                provenance=dict(worker_manifest=WORKER,combined_manifest=SIM,
                                frozen_grid=base['sources']['grid_sha256']),
                worker_anchor_imputed_ns=direct, contrasts='stock_minus_direct',
                scope='descriptive scale comparison; first and steady nested in cumulative',
                groups=result)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('evidence',type=Path)
    p.add_argument('--grid',type=Path)
    a = p.parse_args()
    print(json.dumps(replay(a.evidence,a.grid),sort_keys=True,indent=2,allow_nan=False))
