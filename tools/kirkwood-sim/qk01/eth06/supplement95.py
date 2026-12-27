"""ETH-06 R4. Offline plan and reductions after the laboratory's integrity gates.

No transport, calibration or promotion. Inputs are private, already authenticated
by the laboratory. A timing contrast is meaningful only within one workload.
"""
import base64
import csv
import hashlib
import json
import re
from pathlib import Path

MIB = 1 << 20
BASE, RX, NAPI, BOTH = MODES = ('000/000', '010/010', '100/100', '110/110')
ORDERS = {'rx': MODES, 'smb': (NAPI, BOTH, BASE, RX), 'mixed': MODES[::-1]}
PAYLOAD = 'aad1a238b705cba837f47119f42a40f58d4271ebc33fff0be04eed37bc908c62'


def require(ok, name):
    if not ok:
        raise ValueError(name)


def plan():
    return [dict(position=4*i+j, workload=name, selectors=m, cache_mode=[0, 0],
                 T0=False, F25=False, fit_allowed=False,
                 ge1_rx_MiB_at_2_MiB_s=16 if name != 'smb' else 0,
                 ge0_get_MiB_at_read_1_MiB_qd1=49 if name != 'rx' else 0,
                 ge1_https_MiB=4 if name == 'mixed' else 0)
            for i, (name, order) in enumerate(ORDERS.items())
            for j, m in enumerate(order, 1)]


def contrasts(values):
    """Signed natural-unit differences. Preserve identifiable contrasts only."""
    require(set(values) <= set(MODES), 'unknown profile')
    a, r, n, j = [values.get(m) for m in MODES]

    def diff(x, y):
        return None if x is None or y is None else x-y

    return dict(joint=diff(j, a), rx=diff(r, a), rx_with_napi=diff(j, n),
                napi=diff(n, a), napi_with_rx=diff(j, r),
                interaction=diff(diff(j, n), diff(r, a)))


def cpu(start, end, hz):
    require(hz == 100 and len(start) == len(end) == 8, 'NAS ticks')
    ticks = [y-x for x, y in zip(start, end)]
    require(min(ticks) >= 0 and sum(ticks) > 0, 'unusable ticks')
    busy = sum(ticks)-ticks[3]-ticks[4]
    return dict(ticks=ticks, hz=hz, busy_ms=busy*1000/hz,
                busy_fraction=busy/sum(ticks), softirq_ms=ticks[6]*1000/hz)


def tcp(before, after):
    require(all(before[k] == after[k] and before[k] for k in ('cookie', 'inode')),
            'TCP identity')
    out = {}
    for key in ('total_retrans', 'bytes_retrans', 'total_rto', 'dsack_dups',
                'reord_seen', 'rcv_ooopack', 'data_segs_out', 'data_segs_in',
                'bytes_acked', 'bytes_received'):
        a, b = before.get(key), after.get(key)
        out[key] = b-a if type(a) is int and type(b) is int and b >= a else None
    return out


def smb(folder):
    folder = Path(folder)

    def read(name):
        return json.loads((folder/(name+'.json')).read_bytes())

    p, integrity, e, w, census = map(read, ('projection', 'local-integrity',
                                         'endpoint-pair', 'worker', 'census'))
    require(integrity['status'] == 'verified' and integrity['custody_released']
            and p['digest'] == integrity['expected_sha256'] == PAYLOAD, 'SMB integrity')
    require(p['max_read'] == p['window_B'] == p['peak_B'] == MIB
            and p['cipher_id'] == p['max_depth'] == 1 and p['blocked'] == 0
            and p['eligible'] == 49 and p['lengths'] == [MIB]*49
            and p['offsets'] == list(range(0, 49*MIB, MIB)), 'SMB geometry')
    with (folder/'get.csv').open(newline='') as f:
        rows = list(csv.DictReader(f))
    require(rows[0]['event'] == 'begin' and rows[-1]['event'] == 'end', 'SMB boundaries')
    start, end = int(rows[0]['start_ns']), int(rows[-1]['end_ns'])
    sinks = [int(x['end_ns']) for x in rows if x['event'] == 'sink']
    require(end-start == p['duration_ns'] and len(sinks) == 49
            and [v-start for v in sinks] == p['sink']
            and start < min(sinks) <= max(sinks) <= end, 'SMB clock')
    gaps = [b-a for a, b in zip([start]+sinks, sinks)]
    require(min(gaps) > 0 and max(gaps[1:]) == p['max_between_sinks_ns'], 'SMB delivery')
    require(e['status'] == 'complete' and not e['partial'] and w['verified']
            and [x['side'] for x in census] == ['before', 'after'], 'SMB endpoints')
    a, b = [v['nas'] for v in e['rows']]
    require(a['begin_ns'] <= a['end_ns'] < b['begin_ns'] <= b['end_ns'], 'NAS clock')
    for side, c in zip((a, b), census):
        require(c['server_trace_off'] and c['socket_inode'] == side['tcp']['inode']
                and all(c[k] == side['worker'][k] for k in ('pid', 'start')), 'census')
    require(all(census[0][k] == census[1][k] for k in ('pid', 'start', 'server_tcp_sha256')),
            'worker identity')
    x, y = w['boundaries']
    ticks = [y[k]-x[k] for k in ('user_ticks', 'system_ticks')]
    require(min(ticks) >= 0 and w['period_hz'] == 100, 'worker ticks')
    require(x['start_ns'] <= x['end_ns'] <= start < end <= y['start_ns'] <= y['end_ns'],
            'worker bracket')
    return dict(app_pc_ns=[start, end], sinks_pc_ns=[sinks[0], sinks[-1]],
                duration_ns=end-start, MiB_s=49e9/(end-start), gaps_ns=gaps,
                ge500ms=sum(v >= 500_000_000 for v in gaps),
                worker_ticks=ticks, worker_ms_per_MiB=sum(ticks)*10/49,
                system_nas_ns=[a['begin_ns'], b['end_ns']],
                system=cpu(a['system']['ticks'], b['system']['ticks'], 100),
                nas_tcp=tcp(a['tcp'], b['tcp']))


def rx(pair):
    q = pair['result']
    require(pair['status'] == 'complete' and not pair['unconfirmed'] and q['MiB'] == 16 and q['rate_MiB_s'] == 2
            and q['source'] == 'i3' and q['target'] == 'ge1'
            and all(q[k] is True for k in ('integrity', 'rate_match', 'generator_headroom',
                                           'receiver_headroom')), 'RX qualification')
    r, t = [pair['details'][k] for k in ('rx', 'tx')]
    for d in (r, t):
        require(d['verified'] is True and d['id'] == q['id'] and d['MiB'] == 16
                and d['rate_MiB_s'] == 2 and
                all(d[k]['tcp']['snd_mss'] == 1448 for k in ('before', 'after')), 'RX identity')

    def info(d):
        return tcp(d['before']['tcp'], d['after']['tcp'])

    sender, receiver = info(t), info(r)
    require(sender['bytes_acked'] == receiver['bytes_received'] == 16*MIB, 'RX bytes')
    first, last = r['first_io_ns'], r['end_ns']
    marks = r['progress_ns']
    require(len(marks) == 16 and all(x < y for x, y in zip(marks, marks[1:]))
            and first < marks[0] < marks[-1] <= last, 'RX progression')
    sync = pair['sync']['rx']
    require(len(sync) == 3 and all(x['reply_ns'] <= y['send_ns']
                                   for x, y in zip(sync, sync[1:])), 'RX clock order')
    bounds = []
    for item in sync:
        lo, hi = [item[k]-item['remote_ns'] for k in ('send_ns', 'reply_ns')]
        require([lo, hi] == item['offset_bounds_pc_minus_local_ns'] and lo <= hi, 'clock')
        bounds += [lo, hi]
    require(sync[0]['remote_ns'] <= sync[1]['remote_ns'] < first < last < sync[-1]['remote_ns']
            and first+max(bounds) < last+min(bounds), 'RX bracket')
    require(r['start_ns'] <= first, 'RX start')
    return dict(rx_inner_pc_ns=[first+max(bounds), last+min(bounds)],
                offset_span_ns=max(bounds)-min(bounds), rx_nas_ns=[first, last],
                duration_ns=last-r['start_ns'], MiB_s=16e9/(last-r['start_ns']),
                progress_ns=[x-first for x in marks], max_gap_ns=r['gap_ns'],
                task_ms_per_MiB=r['cpu_ns']/16e6, sender_tcp=sender, receiver_tcp=receiver,
                system=cpu(r['before']['ticks'], r['after']['ticks'], r['hz']))


def peer_info(samples):
    """Linux TCP_INFO little endian on i3. Peer counters are not NAS TX."""
    a, b = [base64.b64decode(v, validate=True) if v is not None else b'' for v in samples]
    require(max(len(a), len(b)) <= 256, 'peer TCP_INFO')
    out = {}
    for name, pos, size in [('total_retrans', 100, 4), ('bytes_received', 128, 8),
                            ('data_segs_in', 152, 4), ('rcv_ooopack', 224, 4)]:
        out[name] = None
        if min(len(a), len(b)) >= pos+size:
            x, y = [int.from_bytes(v[pos:pos+size], 'little') for v in (a, b)]
            if y >= x:
                out[name] = y-x
    return out


def concurrent(download, inbound, web):
    """Independent clocks. Sync envelope assumes offset remains inside sampled extrema."""
    t, u = download['app_pc_ns']
    f, l = download['sinks_pc_ns']
    a, b = inbound['rx_inner_pc_ns']
    x, y = web['pc_bound_ns']
    require(a <= t < f <= x < y <= l <= u <= b, 'overlap')
    first_marker, last_marker = web['smb_sink_ns']
    require(f <= first_marker <= x < y <= last_marker, 'SMB marker order')
    marks = web['offsets_ns']
    duration = web['end_ns']-web['start_ns']
    require(web['tls'] in ('TLSv1.2', 'TLSv1.3') and web['bytes'] == 4*MIB
            and web['sha256'] == hashlib.sha256(bytes(4*MIB)).hexdigest()
            and len(marks) == 64 and all(x < y for x, y in zip(marks, marks[1:]))
            and 0 < marks[0] <= marks[-1] <= duration, 'HTTPS integrity')
    return dict(https_duration_ns=duration, https_MiB_s=4e9/duration,
                https_first_ns=marks[0], https_max_gap_ns=max(y-x for x, y in zip(marks, marks[1:])),
                peer_tcp=peer_info(web['info']), https_nas_tx_retrans=None,
                margins_pc_ns=[t-a, x-f, l-y, b-u])


def block(workload, receipts):
    """Check separately authenticated 95 returns before contrasting any metric.

    The caller verifies the raw manifest and binding to each physical boot.
    Never combine fragments, other campaigns or repeats into a block.
    """
    require(workload in ORDERS, 'workload')
    expected = [r for r in plan() if r['workload'] == workload]
    require(len(receipts) == len(expected), 'partial block')
    require(all(re.fullmatch('[a-f0-9]{64}', r[key]) for r in receipts
                for key in ('boot_sha256', 'manifest_sha256')), 'missing identity')
    require(len({r['boot_sha256'] for r in receipts}) == 1, 'different boots')
    require(len({r['manifest_sha256'] for r in receipts}) == len(receipts), 'duplicate receipt')
    for spec, r in zip(expected, receipts):
        require(r['campaign'] == 'eth06-95' and
                json.dumps(r['spec'], sort_keys=True) == json.dumps(spec, sort_keys=True),
                'other campaign or order')
        require(r['fit_allowed'] is False and r['admitted'] is True, 'not admitted')
        require(all(r[k] is True for k in ('coverage', 'integrity', 'postflight', 'released')),
                'unconfirmed closure')
        require(r['outer_before'] == r['outer_after'] == BASE
                and r['inner_before'] == r['inner_after'] == spec['selectors']
                and r['probes_off'] is True, 'profile drift')
    return {r['spec']['selectors']: r['metrics'] for r in receipts}
