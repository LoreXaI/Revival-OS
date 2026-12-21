# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the bounded observations. No device I/O, fit or phase selection."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
from . import check_idle


def require(ok, label):
    if not ok:
        raise ValueError(label)


def examine(record):
    require(not record['forced_sampling'] and not record['fit_allowed'], 'scope')
    rows = record['frames']
    require([r['label'] for r in rows] == ['pre0', 'post0', 'pre1', 'post1'] +
            [f'wait{i}' for i in range(8)], 'inventory')
    require(all(a['uptime_cs'][1] <= b['uptime_cs'][0] for a, b in zip(rows, rows[1:])), 'clock')
    for row in rows:
        t, u = row['uptime_cs']
        require(t <= row['stat_cs'][0] <= row['stat_cs'][1] <= u, 'I/O bracket')
        require(row['counters']['md'] == rows[0]['counters']['md'], 'array activity')
        require(row['sampler_s'] <= row['evaluation_s'] <= u//100, 'evaluation')
    require(len(record['events']) == 2, 'two members')
    out = []
    for i, event in enumerate(record['events']):
        lo, hi = rows[i*2:i*2+2]
        start, end = event['examine_cs']
        require(lo['uptime_cs'][1] <= start < end <= hi['uptime_cs'][0], 'examine bracket')
        require(event['role'] == i and event['physical_wake_time'] is None, 'identity')
        for k, v in hi['counters'].items():
            delta = [y-x for x, y in zip(lo['counters'][k], v, strict=True)]
            expected = [12, 82, 0, 0] if k in ('whole'+str(i), 'part'+str(i)) else [0]*4
            require(delta == expected, 'single-member delta')
        states = [r['members'][i] for r in rows]
        j = next(j for j, r in enumerate(states) if r['power'] == 'spinning')
        require(j > 0 and all(r['input_power'] == r['power'] ==
                ('standby' if n<j else 'spinning') for n, r in enumerate(states)), 'power')
        require(rows[j-1]['generation'] != rows[j]['generation'], 'generation')
        require(all(states[j][k] == states[0][k]+1 for k in ('wakes','acquisitions','attempts')),
                'new state without new sample')
        require(states[0]['attr_at'] is None and states[j]['attr_at'] == rows[j]['sampler_s'],
                'attribute time')
        span = [rows[j-1]['uptime_cs'][0]-end, rows[j]['uptime_cs'][1]-end]
        require(event['cache_change_bracket_after_end_cs'] == span and
                event['first_visible_after_end_cs'] == [v-end for v in rows[j]['uptime_cs']],
                'visibility')
        out.append(span)
    return out


def descriptors(data):
    require(data['matched'] and not data['authorizes_get'] and not data['fit_allowed'], 'scope')
    n, c = data['N'], data['C']
    skew = c['action_ns'] - n['action_ns']
    require(data['action_skew_ns'] == skew and abs(skew) <= 25_000_000, 'action skew')
    require(len(n['horizons_ns']) == 3 and all(max(x,v) <= min(y,w) for (x,y),(v,w)
            in zip(n['horizons_ns'], c['horizons_ns'], strict=True)), 'overlap')
    require([v['cold_classes'] for v in n['roles']] == [v['cold_classes'] for v in c['roles']],
            'starting classes')
    out = {}
    for arm, row in [('N', n), ('C', c)]:
        require(not row['requested_login'] and row['read_B']==0, 'workload')
        require(len(row['rpc_ns']) == 4 and sum(row['rpc_ns']) == row['sum_rpc_ns'], 'rpc')
        cold = sum(sum(s['cold_classes'].values()) for s in row['roles'])
        added = [v['added_state'] for v in row['roles']]
        require(cold == 66 and added == ([1,0,1] if arm=='N' else [0,0,0]), 'shape')
        require(row['fds'] == [cold] + [cold+sum(added)]*3, 'descriptor count')
        g = row['guard']
        require(0 < g['end_ns'] < g['halt_ns'] < 25_000_000_000 and
                g['after_halt_left_ns'] == 25_000_000_000-g['halt_ns'], 'deadline')
        for role, limit in [('health',9), ('irq',3)]:
            guard = g['roles'][role]
            start, end = guard['first_post_send_reply_after_end_ns']
            require(0 < start <= end <= g['halt_ns']-g['end_ns'] and
                    guard['max_gap_including_start_ns'] <= limit*10**9 and
                    guard['device_lease_left_ns'] > 0, 'post sample')
        out[arm] = dict(extra_fds=sum(added), rpc_sum_ns=row['sum_rpc_ns'],
                        remaining_at_halt_ns=g['after_halt_left_ns'])
    return out


def replay(root):
    folder = root/'resume-v2'
    def read(name):
        return json.loads((folder/name).read_bytes())
    proof = read('manifest.json')
    for name, digest in proof['attachments'].items():
        require(Path(name).name == name and sha256((folder/name).read_bytes()).hexdigest() == digest,
                'attachment digest')
    spans = check_idle.report(*(check_idle.verified(path, pin) for path,pin in (
        (root/'fix-v1/idle.json',check_idle.STANDBY),
        (folder/'idle-spinning.json',check_idle.SPINNING),
        (folder/'idle-review.json',check_idle.REVIEW))))
    require(spans == read('spans.json'), 'spans')
    with (root/'operational-v1/objectives.tsv').open() as stream:
        old = {r['id']:r['rev14_status'] for r in csv.DictReader(stream, delimiter='\t')}
    coverage = read('coverage.json')
    rows = coverage['objectives']
    require(len(old) == len(rows) == 38 and coverage['counts']==dict(Counter(old.values()))
            and {r['id']:r['status'] for r in rows} == old and
            all(r['status']==r['proposed_status'] for r in rows), 'objective drift')
    gate = read('admission.json')
    require(gate['limit_s'] == 300 and max(gate['ages_s']) > gate['limit_s'] and
            gate['gets']==0 and not gate['admitted'], 'precheck')
    web = read('web-image.json')
    require(web['replicas_byte_identical'] and web['rollback_copy_byte_identical'] and
            web['storage_inode_stats_equal'] and len(web['preserved_storage'])==9 and
            list(web['changes'])==['usr/lib/revival/web-access-policy.sh'] and
            not web['installed'] and not web['signed'], 'web')
    return dict(observed_change_after_read_cs=examine(read('examine.json')),
                controls=descriptors(read('fd.json')), objectives=len(rows),
                stock_started=False, scored=False, fit_allowed=False)


if __name__ == '__main__':
    print(json.dumps(replay(Path(sys.argv[1])), sort_keys=True, indent=2))
