# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck the public arithmetic of lot 95 after handoff. No device or private boot input."""
import json
from pathlib import Path
import sys

from . import isolation95, score95 as score, supplement95 as s, transfer95 as tr


def audit_cell(row):
    d, m, x = row['detail'], row['metrics'], row['extra']
    cpu = s.cpu([0]*8, d['global_ticks'], 100)
    s.require(all(cpu[k] == m[k] for k in ('busy_ms', 'softirq_ms'))
              and cpu['busy_fraction'] == x['busy_fraction']
              and sum(cpu['ticks'])*10 == x['span_ms'], 'CPU counters')
    for protocol, key in [('rx', 'ge1_rx_MiB_at_2_MiB_s'),
                          ('smb', 'ge0_get_MiB_at_read_1_MiB_qd1'),
                          ('https', 'ge1_https_MiB')]:
        dose = row['spec'][key]
        if not dose:
            continue
        s.require(m[protocol+'_MiB_s'] == dose*1e9/m[protocol+'_ns'], 'rate')
        if protocol == 'smb':
            g = d['smb_gaps_ns']
            s.require(len(g) == 49 and g[0] == m['smb_first_ns'] and max(g[1:]) == m['smb_gap_ns']
                      and sum(t >= 500_000_000 for t in g) == m['smb_ge500ms']
                      and sum(d['smb_task_ticks'])*10/dose == x['smb_task_ms_MiB'], 'SMB')
        else:
            p = d[protocol+'_progress_ns']
            s.require(len(p) == (16 if protocol == 'rx' else 64)
                      and all(a < b for a, b in zip(p, p[1:])) and p[-1] <= m[protocol+'_ns'],
                      'progress')
            if protocol == 'https':
                s.require(p[0] == m['https_first_ns'] and max(b-a for a, b in zip(p, p[1:])) ==
                          m['https_gap_ns'] and min(m[f'margin_{i}_ns'] for i in range(4)) >= 0,
                          'concurrency')
            else:
                s.require(p[0] == m['rx_first_MiB_ns'], 'RX')
        if protocol != 'https':
            tx = d[protocol+'_sender']
            n = tx['total_retrans']
            count = tx['data_segs_out']
            s.require(x[protocol+'_total_retrans'] == n
                      and x[protocol+'_retrans_per_MiB'] == (None if n is None else n/dose)
                      and x[protocol+'_retrans_per_kseg'] ==
                      (None if n is None or not count else 1000*n/count), 'TCP')


def audit_custody(folder, obs):
    policy = (folder.parent/'isolation-95-v1/policy.json').read_bytes()
    clocks = json.loads((folder/'custody.json').read_bytes())
    require = s.require
    require(tr.digest(policy) == clocks['policy_sha256'] and
            clocks['diagnostic_05']['admitted'] is False and not obs['rows'][4]['admitted'],
            'excluded 05')
    require(clocks['fit_allowed'] is False and clocks['clock'] == 'host-monotonic-ns',
            'custody scope')
    for pos in (5, 6):
        d = clocks[f'diagnostic_{pos:02}']
        require(not obs['rows'][pos-1]['admitted'] and d['admitted'] is False
                and 0 < d['get_ns'] <= d['outer_metrics_ns'] <= d['guard_ns'] < d['total_ns']
                and d['prepare_ns'] + d['get_ns'] + d['close_ns'] == d['total_ns'],
                'diagnostic only')
    require(d['veto'] == 'flight-storage-guard'
            and set(d['delta_between_readers']) == set(isolation95.KEYS)
            and not any(d['delta_between_readers'].values())
            and min(d['pre_margin_ns'], d['post_margin_ns']) >= isolation95.MIN_NS,
            'excluded 06')
    expected = [r for r in obs['rows'][5:] if r['admitted']]
    for row, slot in zip(expected, clocks['slots'], strict=True):
        spec = row['spec']
        t = slot['times']
        require(slot['position'] == spec['position'] and slot['service'] == spec['workload']
                and t['prepare_ns'] + t['get_ns'] + t['close_ns'] == t['total_ns']
                and 0 < t['get_ns'] == row['metrics']['smb_ns'] <= t['outer_metrics_ns']
                <= t['guard_ns'] < t['total_ns'], 'custody duration')
        if spec['workload'] == 'mixed':
            require('isolation' not in slot, 'active GE1')
            continue
        v = slot['isolation']
        require(min(v['pre_margin_ns'], v['post_margin_ns']) >= isolation95.MIN_NS
                and v['measurement_ns'] == t['outer_metrics_ns']
                and v['quiet_ns'] == v['pre_margin_ns']+v['measurement_ns']+v['post_margin_ns']
                and v['quiet_ns'] >= t['guard_ns'] and len(v['intervals']) == 5,
                'quiet interval')
        for i, change in enumerate(v['intervals']):
            require(set(change) == set(isolation95.KEYS) and
                    all(type(n) is int and n >= 0 and
                        (n == 0 or (i != 2 and k in ('rx_bytes', 'rx_packets', 'multicast')))
                        for k, n in change.items()), 'GE1 delta')


def audit_index(obs):
    """Match the ordered public manifest index to each accepted position once."""
    accepted = {}
    for batch in obs['receipt_indexes']:
        for item in batch['index']:
            n = int(item['id'].split('-')[0])
            s.require(1 <= n <= len(obs['rows']) and n not in accepted
                      and item['status'] in ('admitted', 'excluded'), 'attempt after admission')
            if item['status'] == 'admitted':
                accepted[n] = item['manifest_sha256']
    for n, row in enumerate(obs['rows'], 1):
        s.require((n in accepted) == row['admitted']
                  and accepted.get(n) == row.get('manifest_sha256'), 'receipt index')


def audit_operations(obs, log):
    expected = [(batch['parent'], item) for batch in obs['receipt_indexes']
                for item in batch['index']]
    ok = s.require
    ok(log['fit_allowed'] is False and log['slots'] == len(obs['rows']) == 12
       and log['prior_identity']['manifest_sha256'] == obs['pre_load_manifest_sha256']
       and log['prior_identity']['exposure'] is log['local_r6']['exposure'] is False,
       'pre-start')
    ok(log['exposed'] == list(range(1, 10)) and log['admitted'] == [1, 2, 3, 4, 7, 8]
       and 'diagnostic_09' in log and all(int(item['id'][:2]) < 10 for _, item in expected),
       'closed 95 population')
    if 'diagnostic_09' in log:
        q, d = log['pre_go_09'], log['diagnostic_09']
        ok(q['exposure'] is False and q['last_sync_remaining_ns'] <= q['both_connected_remaining_ns']
           < q['require_ns'] == 24_000_000_000 <= q['last_check_ns'], 'pre-GO 09')
        ok(d['exposed'] is True and d['guards_verified'] is d['admitted'] is False
           and obs['rows'][8]['admitted'] is False and len(d['margins_pc_ns']) == 4
           and min(d['margins_pc_ns']) >= 0 and 0 < d['tls_peer_ns'] < d['get_ns'] < d['rx_ns']
           and d['marker_ns'] < d['final_census_ns'] < d['application_limit_ns'] < d['first_abort_ns'],
           'diagnostic 09')
    seen = []
    admitted = []
    for (batch, item), row in zip(expected, log['attempts'], strict=True):
        pos = row['position']
        ok(batch == row['source'] and pos == int(item['id'][:2])
           and row['manifest_sha256'] == item['manifest_sha256']
           and row['admitted'] is (item['status'] == 'admitted')
           and type(row['exposure']) is bool and pos not in seen, 'operational log')
        if row['exposure']:
            seen.append(pos)
        if row['admitted']:
            ok(row['exposure'] and row['reason'] is None and row['outer_postflight_rc'] == 0,
               'missing exposure')
            admitted.append(pos)
        else:
            ok(row['reason'], 'missing reason')
    ok(seen == log['exposed'] and admitted == log['admitted']
       and log['pre_load_rejections'] == 2 + len(expected) - len(seen)
       and log['post_load_exclusions'] == len(seen) - len(admitted), 'coverage totals')


def audit(root):
    folder = root/'close-95-v1'
    binding = json.loads((root/'transfer-95-v1/binding.json').read_bytes())
    commit = json.loads((root/'freeze-95-v1/commitment.json').read_bytes())
    forecast = score.unpack((folder/'forecast.json').read_bytes(), commit['forecast_sha256'])
    obs = json.loads((folder/'observed.json').read_bytes())
    rating = json.loads((folder/'score.json').read_bytes())
    s.require(tr.digest(tr.pack(forecast['rows'])) == binding['rows_sha256'] and
              tr.digest(tr.pack(binding)) == obs['transfer_binding_sha256'] and
              obs['boot_proof_sha256'] == binding['boot_proof_sha256'] and
              obs['forecast_sha256'] == binding['original_forecast_sha256'] == commit['forecast_sha256']
              and rating['transferred_forecast_sha256'] == binding['transferred_forecast_sha256']
              and obs['scope'] == 'transferred' and rating['scope'] == 'transfer'
              and obs['fit_allowed'] is rating['fit_allowed'] is False, 'binding')
    audit_index(obs)
    audit_operations(obs, json.loads((folder/'operations.json').read_bytes()))
    audit_custody(folder, obs)
    seen = set()
    for spec, f, row, cell in zip(s.plan(), forecast['rows'], obs['rows'], rating['cells'], strict=True):
        s.require(spec == row['spec'], 'plan')
        if not row['admitted']:
            s.require(cell is None, 'missing observation')
            continue
        s.require(all(row[k] is True for k in ('coverage', 'integrity', 'postflight', 'released',
                                              'probes_off')) and row['manifest_sha256'] not in seen,
                  'admission')
        seen.add(row['manifest_sha256'])
        audit_cell(row)
        s.require(cell == {k: score.error(v, row['metrics'][k]) for k, v in f['timing'].items()},
                  'absolute cell error')
    for w in s.ORDERS:
        def subset(rows):
            return {r['spec']['selectors']: r for r in rows if r['spec']['workload'] == w}
        a, b = subset(obs['rows']), subset(forecast['rows'])
        group = rating['contrasts'][w]
        if not all(r['admitted'] for r in a.values()):
            s.require(group is None and rating['extra'][w] is None, 'partial group')
            continue
        s.require(set(group) == set(a[s.BASE]['metrics']), 'contrast keys')
        for k, results in group.items():
            ref = s.contrasts({m: {**v['timing'], **v['delta_only']}[k] for m, v in b.items()})
            actual = s.contrasts({m: v['metrics'][k] for m, v in a.items()})
            expected = {key: dict(**score.error(ref[key], val), absolute_if_zero=abs(val))
                        for key, val in actual.items()}
            s.require(expected == results, 'contrast error')
        extras = {k: s.contrasts({m: v['extra'][k] for m, v in a.items()})
                  for k in a[s.BASE]['extra']}
        s.require(extras == rating['extra'][w], 'secondary contrasts')
    return len(seen)


if __name__ == '__main__':
    print('ETH-06 95 verified measurements:', audit(Path(sys.argv[1])))
