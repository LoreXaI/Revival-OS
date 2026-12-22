# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only validation view of SYS-01 finalists. No joint timing model or fit."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median

from eth06.observer import worker_transfer as transfer
from eth06.observer.cumulative import socket_worker
from eth06.observer.worker_transfer import check, pinned

SOCKET = '62a855e729f2e5be54e0bf715401c678f9ce4cafa7466740d0f1edc28b987bd1'
WEB = 'e733f0671668f5d9825c6cd8ad7661f798c1e3ffd40df0c0fa64d0f4a385e8eb'
# Identity supplied by the build owner. The public replay has no firmware image.
PROFILE = {
    'status': 'experimental',
    'commit': '486acd44ad34a3d06246714bf99096542b160069',
    'p1_sha256': 'b9f89c0c7442ae9b787d5a4923a5e6812a0ef3bd65a8c0fb6f819de4bb6eed2f',
    'features': ['direct', 'socket_per_message', 'telemetry_cgi_c', 'fan-sensors'],
    'source_sha256': {
        'buildroot/full-system/samba-s1/tx.c': 'e86e49428ae46003c5054bfeca146993f108cfdcf442985b7149d443cacc924f',
        'buildroot/package/revival-lan-observer/telemetry-cgi': '0599d8e7b77a8e26dffc5618395c550faff607f8b1501dd70ca0e489625d561b',
        'ui/phase4/telemetry.c': '4c3b8f02ccd413aac93db0dfdacb847a159a180f9088f0d25e47e2a54c8b5493',
        'buildroot/thermal-autonomy/stable/fan-sensors.sh': '207d210e38861faf69e24cfdee81b5180edba8486b14637a6bb00e07a4c89ebc',
    },
    'fan_sensors': {'ordinary_reads_on_full_path': 9, 'cpu_ns': None,
                    'retained_cat': ['rdN/state', 'sync_action']},
    'combined_v1_arm': None, 'joint_measurement': None, 'joint_prediction': None,
}


def bundle(root, name, pin):
    src = root/name
    mf = json.loads(pinned(src/'manifest.json', pin))
    check(mf['version'] == name and mf['fit_allowed'] is False
          and mf['promotion'] is None, 'scope')
    return mf, {k: json.loads(pinned(src/k, v)) for k, v in mf['attachments'].items()}


def socket(root):
    mf, files = bundle(root, 'socket-five-v1', SOCKET)
    for name, info in mf['sources'].items():
        if name.endswith('.py'):
            pinned(Path(socket_worker.__file__).with_name(name), info['sha256'])
    order = socket_worker.verify_design(root/'socket-cost-v1/comparison-design.json')
    result = socket_worker.reduce_supplement(files['observations.json'], order,
                                            root/'socket-stop-v1/supplement.json')
    check(result == files['worker.json'] and result['confirmatory_verdict'] is None,
          'supplement replay')
    costs = json.loads(pinned(root/'socket-cost-v1/costs.json', mf['sources']['mem02']['sha256']))
    gross = costs['observed_stock']['cpu_ns']['repeated_pairs_total']
    check(gross == result['external_reference']['mem02_stock_gross_repeated_pair_sum_ns']
          and costs['worker_saving_ns'] is None and costs['fit_allowed'] is False, 'MEM-02')
    contrasts = result['direct_minus_both']
    metrics = files['secondary.json']['metrics']
    return dict(parent=result['parent_verdict'], confirmatory_verdict=None,
                analysis=mf['analysis'], worker_saving_ms_get={
                    key: x['mean'] for key, x in contrasts.items()},
                original_then_supplement_ms_get=[mean(x) for x in
                    (contrasts['cumulative']['ms_per_get'][:3], contrasts['cumulative']['ms_per_get'][3:])],
                secondary={key: {arm: metrics[key][arm]['mean'] for arm in ('direct', 'both')}
                           for key in ('throughput_mib_s', 'cpu_global_ms_per_mib')},
                mem02_stock_gross_cpu_ns=gross,
                avoided_accept_close=costs['saved_pairs_in_message_replay'])


def web(files):
    rows = files['observations.json']
    cmp = files['comparison.json']
    custody = files['custody.json']
    check(custody['independent_restorations'] == 4 and custody['verified_payloads'] == 20
          and custody['https_responses'] == 8 and len(rows) == 4, 'web coverage')
    variants = ['stock', 'candidate', 'candidate', 'stock']
    requests = {k: [] for k in variants}
    for i, (row, receipt) in enumerate(zip(rows, custody['arms'], strict=True)):
        check((row['variant'], row['pair'], row['position']) == (variants[i], i//2+1, i%2+1)
              and row['manifest_sha256'] == receipt['manifest_sha256']
              and receipt['standby_unchanged'] and receipt['postflight']
              and receipt['verified_release'], 'web pairing')
        check([q['get'] for q in row['https']] == [1, 4]
              and all(q['overlap_ms'] == q['latency_ms'] > 0 for q in row['https']), 'web timing')
        requests[row['variant']].extend(q['latency_ms'] for q in row['https'])
        worker = row['worker']
        check(worker['payload_mib'] == 245
              and row['measures']['throughput_mib_s'] == 245e9/worker['elapsed_ns'], 'block')
    med = {k: median(v) for k, v in requests.items()}
    check(med == cmp['https_median_ms'], 'web median')
    delta = {}
    for key in ('throughput_mib_s', 'global_busy_ms', 'max_steady_gap_ms'):
        vals = [r['measures'][key] for r in rows]
        delta[key] = [vals[1]-vals[0], vals[2]-vals[3]]
        check(delta[key] == cmp['contrasts'][key]['candidate_minus_stock'], key)
    return dict(samba='stock', requests_each=4, nominal_offsets_ms=[150, 15150],
                https_median_ms=med, candidate_minus_stock_ms=[
                    b-a for a, b in zip(requests['stock'], requests['candidate'], strict=True)],
                secondary_pair_deltas=delta, cgi_cpu_ns=None)


def frozen(path, direct_ns, reuse_pairs, raw=None):
    """Check one-factor worker contrasts across all other bits and contexts."""
    mf = json.loads(pinned(path/'manifest.json', transfer.SIM))
    pins = mf['attachments']
    plan = json.loads(pinned(path/'plan.json', pins['plan.json']))
    coeff = plan['multiplicities']['host_replay_avoided_accept_close_per_READ']
    check(plan['bit_order'][:2] == ['direct', 'reuse']
          and 6*coeff['8']+coeff['1'] == reuse_pairs, 'model geometry')
    if raw is None:
        data = pinned(path/'predictions.csv', pins['predictions.csv'])
        rows = csv.DictReader(data.decode().splitlines())
    else:
        data = pinned(raw, mf['sources']['grid_sha256'])
        rows = map(json.loads, data.splitlines())
    table = {}
    for row in rows:
        ctx = tuple(row[k] for k in ('profile', 'nfs', 'dashboard', 'pressure', 'disk'))
        if raw is not None:
            ctx += (row['phase'],)
        arms = table.setdefault(ctx, {})
        check(row['arm'] not in arms, 'duplicate arm')
        arms[row['arm']] = (int(row['worker_ns_p50']) if raw is None
                            else row['result']['worker_ns'])
    phases = len(plan['health_phase_16ths']) if raw is None else 1
    check(len(table)*16*phases == plan['windows'] == 9216, 'cells')
    scenarios = {}
    for ctx, arms in table.items():
        check(set(arms) == set(plan['arms']), 'missing arm')
        p = plan['scenarios'][ctx[0]]
        values = [direct_ns*p['direct_pct']//100, reuse_pairs*p['reuse_us']*1000]
        for i, expected in enumerate(values):
            for arm in plan['arms']:
                if arm[i] == '0':
                    other = arm[:i]+'1'+arm[i+1:]
                    check(arms[arm]-arms[other] == expected, 'frozen worker contrast')
        scenarios[ctx[0]] = values
    return scenarios


def replay(evidence, raw=None):
    root = evidence/'eth06'
    direct = transfer.replay(evidence)
    reuse = socket(root)
    mf, files = bundle(root, 'web-f3-v1', WEB)
    check(mf['sources']['worker_protocol']['sha256'] == transfer.WORKER, 'web protocol')
    refs = frozen(root/'combined-v1', direct['worker_anchor_imputed_ns'], reuse['avoided_accept_close'])
    if raw is not None:
        check(refs == frozen(root/'combined-v1', direct['worker_anchor_imputed_ns'],
                             reuse['avoided_accept_close'], raw), 'raw and aggregate contrasts')
    cpu = {k: {part: item['saving_mean_ms_get'] for part, item in group['worker'].items()}
           for k, group in direct['groups'].items()}
    comparisons = {}
    for idx, (name, observed) in enumerate([
            ('stock_minus_direct', cpu['all']['cumulative']),
            ('direct_minus_both', reuse['worker_saving_ms_get']['cumulative'])]):
        comparisons[name] = {profile: dict(worker_assumption_ns=effects[idx],
                             observed_minus_assumption_ms_get=round(observed-effects[idx]/1e6, 6))
                             for profile, effects in refs.items()}
    return dict(schema='sys01-finalists-v1', profile_identity=PROFILE,
                sources={**direct['provenance'], 'socket_manifest': SOCKET, 'web_manifest': WEB},
                evaluation='descriptive scale checks on H3 e08, separate treatment populations',
                new_samples=0, frozen_rows=9216, raw_replayed=raw is not None,
                direct_worker_saving_ms_get=cpu, reuse_on_direct=reuse, cgi_on_stock=web(files),
                worker_scale_checks=comparisons, score=None, fit_allowed=False,
                promotion=None, global_decision=None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--grid', type=Path, help='optional sealed original JSONL')
    args = parser.parse_args()
    print(json.dumps(replay(args.evidence, args.grid), sort_keys=True, indent=2, allow_nan=False))
