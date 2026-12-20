#!/usr/bin/env python3
"""Offline C2+C0 reductions for Kirkwood K5. Python 3.10+, standard library."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

import k5_snapshots


EVIDENCE = Path(__file__).resolve().parents[2]
ETH = '5ae610359aea6580335a93343b0538ef2c437ac5'
C2_NOTES = '7c25219c0186714a822db6d9b274cd7888ac63595f4d834e90472f2fcb5678e9'
MIB = 1 << 20
NS = 10**9
TCP = ('bytes_sent', 'bytes_retrans', 'total_retrans')


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique(keys):
    result = {}
    for key, value in keys:
        check(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def decode(data):
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
            + '\n').encode('utf-8')


def count(value):
    check(type(value) is int and value >= 0, 'expected a nonnegative integer')
    return value


def seconds(value):
    check(type(value) in (float, int) and math.isfinite(value) and value >= 0,
          'invalid duration')
    return round(value * NS)


def historical():
    """Recover only anonymous, published C2 aggregates. No synthetic endpoints."""
    def rows(name):
        src = f'{ETH}:docs/evidence/v1.91-rc1/smb-server-data/ethernet-c-series/{name}-windows.tsv'
        data = subprocess.check_output(['git', 'show', src], cwd=EVIDENCE)
        return csv.DictReader(io.StringIO(data.decode('utf-8')), delimiter='\t')

    def key(row):
        return tuple(int(row[k]) for k in ('series', 'window', 'rx_usecs', 'tx_usecs', 'nfs_offer'))

    flows = {}
    for row in rows('tcp'):
        k = key(row), row['service']
        check(k not in flows, 'duplicate historical TCP pair')
        flows[k] = dict(elapsed_ns=int(row['elapsed_us']) * 1000, same_socket=True,
                        **{field: int(row[field]) for field in TCP})

    replicas = Counter()
    for row in rows('coalescence'):
        series, index, rx, tx, offer = key(row)
        check(row['build'] == 'c2-c0-base' and row['smb_status'] == 'bench_cutoff'
              and offer in (0, 8), 'unsupported historical series')
        replicas[series, offer] += 1
        elapsed = int(row['elapsed_s'])
        values = {}
        for protocol in ('smb', 'nfs'):
            # Check that the post-cutoff digest did not include extra bytes.
            verified = int(row[f'{protocol}_bytes_verified'])
            useful = float(row[f'{protocol}_mib_s']) * MIB * elapsed
            check(abs(verified - useful) < 1e-5, 'useful and verified bytes differ')
            values[f'{protocol}_bytes'] = verified
            values[f'{protocol}_verified_bytes'] = verified
        for field in ('c0_polls', 'c0_tx_reclaimed', 'c0_rx_processed', 'c0_rx_refilled',
                      'c0_rx_refill_failed', 'mac_tx_good_frames', 'rx_discard',
                      'md_read_sectors', 'dashboard_count', 'dashboard_errors'):
            values[field] = int(row[field])
        for pct in ('p95', 'p99'):
            values[f'dashboard_{pct}_ns'] = round(float(row[f'dashboard_{pct}_ms']) * 10**6)
        yield dict(series=series, window=index, replica=replicas[series, offer],
                   pair_id=f'p{offer}-{replicas[series, offer]}',
                   status='success', rx_usec=rx, tx_usec=tx, md_state='idle',
                   nfs_offer=offer, read_max_bytes=8 * MIB, elapsed_ns=elapsed * NS,
                   smb_pause_ns=seconds(float(row['smb_max_pause_s'])),
                   integrity=True, censored=True, **values,
                   tcp={p: flows.pop((key(row), p)) for p in ('smb', 'nfs')})
    check(not flows and len(replicas) == 14 and set(replicas.values()) == {3},
          'incomplete historical coverage')


def delta(first, last):
    return count(count(last) - count(first))


def socket_delta(points, protocol):
    """Match inside one window. Cookie values stay in the private input."""
    if len(points) != 2 or not all(p.get(protocol) for p in points):
        return dict(same_socket=None, reason='no_pair')
    first, last = (point[protocol] for point in points)
    a, b = first['sockets'], last['sockets']
    if len(a) != 1 or len(b) != 1:
        return dict(same_socket=None, reason='ambiguous' if a and b else 'no_pair')
    if a.keys() != b.keys():
        return dict(same_socket=False, reason='socket_replaced')
    before, after = next(iter(a.values())), next(iter(b.values()))
    if not all(name in before and name in after for name in TCP):
        return dict(same_socket=True, reason='missing_tcp_counters')
    try:
        values = {name: delta(before[name], after[name]) for name in TCP}
    except ValueError:
        return dict(same_socket=True, reason='counter_regression')
    t0, t1 = (count(p['nas_us']) * 1000 for p in (first, last))
    check(t1 > t0, 'TCP endpoints out of order')
    return dict(same_socket=True, start_ns=t0, end_ns=t1, elapsed_ns=t1 - t0, **values)


def counters(before, after):
    """NAS uptime midpoints and CPU tick deltas, separate from the client clock."""
    for point in (before, after):
        check(point['coherent'] is True and point['uptime'] <= point['uptime_end'],
              'incoherent snapshot')
        check(point['clk_tck'] == 100 and point['port_eth0']['c0_irq_snapshots'] == 0,
              'unsupported clock or diagnostic mode')
    check(before['uptime_end'] < after['uptime'], 'overlapping snapshots')
    t0, t1 = ((seconds(p['uptime']) + seconds(p['uptime_end'])) // 2
              for p in (before, after))
    cpu = {i: delta(before['cpu'][i], after['cpu'][i]) * (NS // 100)
           for i in (0, 1, 2, 5, 6)}  # user, nice, system, irq, softirq
    result = dict(counter_start_ns=t0, counter_end_ns=t1, cpu_ns=sum(cpu.values()),
                  softirq_ns=cpu[6])
    if before['sync_action'] == after['sync_action']:
        result['md_state'] = before['sync_action']
    for src, dst in (
            ('irq', 'irq_eth'), ('good_frames_sent', 'mac_tx_good_frames'),
            ('c0_napi_polls', 'c0_polls'), ('c0_napi_complete_calls', 'complete_calls'),
            ('c0_tx_reclaimed', 'c0_tx_reclaimed'), ('c0_rx_processed', 'c0_rx_processed'),
            ('c0_rx_refilled', 'c0_rx_refilled'), ('c0_rx_refill_failed', 'c0_rx_refill_failed'),
            ('rx_discard', 'rx_discard'), ('rx_overrun', 'rx_overrun')):
        result[dst] = delta(before['port_eth0'][src], after['port_eth0'][src])
    return result


ETH_T0 = '35fd328f47e91cc4a025f7d33ac393b4cdebc062'


def synthetic_input():
    data = (EVIDENCE / 'tools/ethernet/eth-t0/synthetic.jsonl').read_bytes()
    check(sha256(data).hexdigest() ==
          '2cd1608e13722535e1a585b5dd0948658c05e8487e8d433046f52935264cdc2d',
          'unexpected ETH-T0 synthetic fixture')
    return [decode(line) for line in data.splitlines()]


def write(directory, manifest, tables):
    """Build and verify in a fresh directory, never append to an old batch."""
    files = {name + '.jsonl': b''.join(encode(row) for row in rows)
             for name, rows in tables.items()}
    manifest = dict(manifest, file_hashes={name: sha256(data).hexdigest()
                                           for name, data in files.items()})
    directory.parent.mkdir(parents=True, exist_ok=True)
    check(not directory.exists(), 'batch already exists')
    with tempfile.TemporaryDirectory(dir=directory.parent) as tmp:
        stage = Path(tmp) / 'batch'
        stage.mkdir()
        (stage / 'manifest.json').write_bytes(encode(manifest))
        for name, data in files.items():
            (stage / name).write_bytes(data)
        validate(stage)
        stage.rename(directory)


def read(directory):
    allowed = {'windows.jsonl', 'tcp.jsonl', 'poll.jsonl'}
    required = allowed - {'poll.jsonl'}
    names = {path.name for path in directory.iterdir() if path.is_file() and not path.is_symlink()}
    check(names == {path.name for path in directory.iterdir()} and 'manifest.json' in names,
          'unexpected entry in batch')
    manifest = decode((directory / 'manifest.json').read_bytes())
    hashes = manifest['file_hashes']
    check(required <= set(hashes) <= allowed and names == set(hashes) | {'manifest.json'},
          'missing or unexpected file')
    tables = {}
    for name in hashes:
        data = (directory / name).read_bytes()
        check(sha256(data).hexdigest() == hashes[name], 'data file digest mismatch')
        tables[name.removesuffix('.jsonl')] = [decode(line) for line in data.splitlines()]
    check(tables['windows'], 'no windows')
    return manifest, tables


def reasons(row, default='not_measured', **specific):
    row['missing_reason'] = {key: specific.get(key, default) for key, value in row.items()
                             if value is None and key != 'stop_reason'}
    return row


def controllers(synthetic=False):
    """Fixed reference topology. Never infer a bay or port from sdX."""
    active = dict(controller_id='pcie_7042', path='pcie-intx', bound=True, ports=4,
                  mapping=None, irq=35, ncq=31, sata_count=0, sata_usec=0)
    inactive = dict(controller_id='soc_kirkwood', path='soc', bound=False, ports=2,
                    mapping=None, irq=None, ncq=None, sata_count=None, sata_usec=None)
    if synthetic:
        for host in (active, inactive):
            for key in ('bound', 'irq', 'ncq', 'sata_count', 'sata_usec'):
                host[key] = None
    return [reasons(active, 'synthetic' if synthetic else 'unknown'),
            reasons(inactive, 'synthetic' if synthetic else 'unbound')]


def manifest(batch, sha, *, synthetic=False):
    clocks = (dict(app='synthetic_ns', counter='synthetic_ns') if synthetic else
              dict(app='client-monotonic', counter='nas-uptime', tcp='nas-monotonic'))
    return reasons(dict(
        schema_version='k5-v1', batch_id=batch,
        source_kind='modeled' if synthetic else 'physical', acquisition_sha=sha,
        build_sha=None if synthetic else C2_NOTES, dtb_sha=None,
        device_id='synthetic' if synthetic else 'device1', config_id='c2',
        profile='eth-t0-fixture' if synthetic else 'smb-get',
        clock=clocks, units=dict(time='ns', bytes='B', nfs_offer_Bps='B/s',
                                 read_sectors='512 B', rx_usec='us', tx_usec='us'),
        guard_version=None, diagnostic='synthetic' if synthetic else 'c0-base',
        controllers=controllers(synthetic)), 'synthetic' if synthetic else 'unavailable')


PAUSE = '58028b871fb2ea6e31b35e555a98cabd9bc53980195f5840c8f7d0acd1012199'
REPLICA = '385e6992809360cf0baa6ccb1cc362e591700e56e594c24b975a8f876b5a8fc3'
RUNNERS = {
    'pause-01': PAUSE, 'pause-02': PAUSE,
    'threshold-01': 'ffe39ffb3e09e1a007ee050fa8a68769bd0f0859d3fbe8422c4ba456bdf12a4a',
    'rx-01': 'ae141d51e4a75d760dfe551a02967e5e6ce646f3334e493a86ffdb205693c9ed',
    'threshold-replicate-01': REPLICA, 'validation-01': REPLICA,
}
SESSIONS = {'pause-01': 1, 'pause-02': 1, 'threshold-01': 2,
            'validation-01': 3, 'rx-01': 4, 'threshold-replicate-01': 5}
GUARD = '9cc02c5bc0c6ea14bcc00c8c8e5138145b23cef09dea207d0185e67078460996'
DTB = 'd0f1a865bbe99b5a4d41a97827a1626229eb04851b00c481af2d8aea114488bb'
SMB_ERRORS = {'protocol_timeout': 'timeout', 'interrupted': 'incomplete', 'client_error': 'error',
              'launch_error': 'error', 'integrity_error': 'error', 'short_file': 'incomplete'}
SMB_STATES = set(SMB_ERRORS) | {'bench_cutoff', 'complete'}
STOPS = {
    **SMB_ERRORS,
    'integrity': 'error', 'timeout': 'timeout', 'no_progress': 'no_progress',
    'missing_telemetry': 'missing_telemetry', 'guard_stop': 'guard_stop',
    'precondition_failed': 'precondition_failed', 'incomplete': 'incomplete',
    'cause_unavailable': 'incomplete',
    'endpoint_ssh_exit_255_before_transfer': 'precondition_failed',
    'process_failure': 'error', 'heartbeat_expired': 'guard_stop',
    'irq_limit': 'guard_stop', 'unhandled_changed': 'guard_stop',
}


def bench_manifest(batch, source_sha):
    check(batch in RUNNERS and re.fullmatch('[a-f0-9]{40}', source_sha), 'unknown batch or SHA')
    m = manifest(batch, ETH)
    m.update(dtb_sha=DTB, profile=batch, guard_version=GUARD, runner_sha256=RUNNERS[batch],
             missing_reason={}, build_source='kernel_notes',
             clocksource='orion_clocksource', percentile_method='nearest_rank')
    if batch == 'rx-01':
        del m['percentile_method']
        m.update(application_protocol='ssh', ethernet_sha=source_sha,
                 preflight_runner_sha256='6ecd0fba74f64c014bf4293e82bee5a11776b54c5d4fc470f0e6d5cf12047550',
                 dashboard_summary='median_and_maximum')
    else:
        m.update(samba_sha=source_sha)
    if batch != 'pause-01':
        m.update(snapshot_version=1, fit_allowed=False,
                 validation_only=batch == 'validation-01')
        m['units'].update(cpu_ticks='CLK_TCK', mem_available_kib='KiB', write_sectors='512 B')
    if batch == 'pause-02':
        m.update(supersedes='pause-01',
                 superseded_git_sha='6c405bb087850471627ec7fdb0860542c143d473')
    if batch == 'threshold-01':
        m.update(wire_probe_sha256='44b4cdf94b3cb91c86d932fdfe6f0e84b3b55810fe29818c21b7e8a2fab5ebb6')
    if batch == 'validation-01':
        m.update(model_freeze_sha='85fcc996e4d66e0a69399f6d064ca707acbd8c66',
                 validation_protocol_sha='1c57c802b7aef9337de46d08c19802807d19fdae')
    return m


SSH_NUMERIC = ('planned_rx_bytes', 'planned_tx_bytes', 'application_rx_bytes',
               'application_tx_bytes', 'transfer_ns', 'dashboard_median_ns', 'dashboard_max_ns')
SSH_ABSENT = ('smb_bytes smb_verified_bytes nfs_bytes nfs_verified_bytes read_max_bytes '
              'read_actual_bytes smb_max_pause_ns smb_status smb_post_cutoff_bytes '
              'negotiated_read_bytes pending_requests first_read_ns max_read_gap_ns provider').split()
CASE_FIELDS = (
    'counter_busy_ns counter_first_span_ns counter_last_span_ns '
    'eth_first_send_ns eth_first_reply_ns eth_last_send_ns eth_last_reply_ns '
    'eth_first_uptime_ns eth_last_uptime_ns smb_post_cutoff_bytes negotiated_read_bytes '
    'pending_requests first_read_ns max_read_gap_ns'
).split()


# K5 v1 names on the left. C0 MAC frames are good TX frames, not netdev packets.
WINDOW_FIELDS = {
    'useful_ns': 'elapsed_ns', 'polls': 'c0_polls', 'mac_frames': 'mac_tx_good_frames',
    'tx_descriptors': 'c0_tx_reclaimed', 'rx_processed': 'c0_rx_processed',
    'refill_success': 'c0_rx_refilled', 'refill_failed': 'c0_rx_refill_failed',
    'smb_max_pause_ns': 'smb_pause_ns', 'coverage_ns': 'elapsed_ns',
}
WINDOW_FIELDS.update({key: key for key in (
    'start_ns end_ns counter_start_ns counter_end_ns rx_usec tx_usec read_max_bytes '
    'read_actual_bytes smb_bytes nfs_bytes cpu_ns softirq_ns dashboard_count '
    'dashboard_p95_ns dashboard_p99_ns dashboard_errors complete_calls rx_discard '
    'rx_overrun smb_verified_bytes nfs_verified_bytes worker_cpu_ns'
).split()})
STATUSES = {'success', 'guard_stop', 'error', 'timeout', 'incomplete', 'missing_telemetry',
            'precondition_failed', 'no_progress'}


def window(ref, src, synthetic=False):
    row = {out: src.get(field) for out, field in WINDOW_FIELDS.items()}
    offer = src.get('nfs_offer')
    row.update(ref, replica=src['replica'], status=src['status'],
               pair_id=src['pair_id'], stop_reason=src.get('stop_reason'),
               rx_budget=64, tx_credit=64, refill_credit=64,
               nfs_offer_Bps=offer * MIB if offer else None, irq=src.get('irq'),
               md_state=src.get('md_state'), provider=None, integrity=src.get('integrity'),
               censored=src.get('censored'), storage=[])
    if src.get('acquired'):
        row.update({name: src.get(name) for name in CASE_FIELDS})
        row['coverage_ns'] = src.get('coverage_ns')
        row['smb_status'] = src.get('smb_status')
        row['percentile_method'] = 'nearest_rank'
        if offer is None:
            row['nfs_offer_Bps'] = 0
        if 'snapshots' in src:
            row.update(src['snapshots'])
    if 'md_read_sectors' in src:
        row['storage'].append(reasons(dict(controller_id='pcie_7042', port=None,
                                           scope='md', read_sectors=src['md_read_sectors']),
                                      port='array'))
    for i, member in enumerate(src.get('members', [])):
        row['storage'].append(reasons(dict(controller_id='pcie_7042', scope=f'member{i}',
                                           port=member.get('port'), read_sectors=member['sectors']),
                                      port='unknown'))
    if synthetic:
        return reasons(row, 'synthetic')
    if src.get('application_protocol') == 'ssh':
        row.update(application_protocol='ssh', direction=src['direction'], percentile_method=None)
        row.update({name: src.get(name) for name in SSH_NUMERIC})
    cpu_unusable = src.get('counter_busy_ns') is not None and row['cpu_ns'] is None
    reasons(row, provider='no_per_pdu_attribution',
                   worker_cpu_ns='no_worker_coverage',
                   cpu_ns='ticks_exceed_interval' if cpu_unusable else 'not_measured',
                   nfs_offer_Bps='uncapped' if offer == 0 else 'not_measured')
    if row.get('application_protocol') == 'ssh':
        row['missing_reason'].update(dict.fromkeys(SSH_ABSENT, 'not_applicable'))
        row['missing_reason'].update(dict.fromkeys(
            ('percentile_method', 'dashboard_p95_ns', 'dashboard_p99_ns'), 'short_window'))
        if row['status'] == 'precondition_failed':
            for field in ('start_ns', 'end_ns', 'coverage_ns', 'useful_ns', 'application_rx_bytes',
                          'application_tx_bytes', 'integrity', 'transfer_ns'):
                row['missing_reason'][field] = 'not_started'
    return row


def flow(ref, protocol, data):
    same = data['same_socket']
    reason = data.get('reason', 'not_measured')
    fields = data if same is True and 'reason' not in data else {}
    return reasons(dict(
        ref, protocol=protocol.upper(), flow_id='f1' if protocol == 'smb' else 'f2',
        continuous=same, bytes_delta=fields.get('bytes_sent'),
        retrans_delta=fields.get('total_retrans'), retrans_unit='segments',
        bytes_retrans=fields.get('bytes_retrans'), start_ns=fields.get('start_ns'),
        end_ns=fields.get('end_ns'), elapsed_ns=fields.get('elapsed_ns')), reason)


def physical(records):
    tables = {'windows': [], 'tcp': []}
    for src in records:
        ref = dict(session_id=f"s{count(src['series'])}",
                   run_id=f"r{count(src['series'])}-{count(src['window'])}", window_id='w1')
        tables['windows'].append(window(ref, src))
        for proto in ('smb', 'nfs'):
            if proto in src['tcp']:
                tables['tcp'].append(flow(ref, proto, src['tcp'][proto]))
    return tables


def synthetic():
    samples = synthetic_input()
    ref = dict(session_id='synthetic', run_id='r1', window_id='w1')
    polls = []
    for p in samples:
        reads = p['reads']
        cause = p['no_rearm']
        polls.append(reasons(dict(
            ref, poll_id=f"p{p['poll_id']}", clock=p['clock'], entry_ns=p['entry_ns'],
            main_ns=[r['main_ns'] for r in reads],
            ext_ns=[r['ext_ns'] for r in reads if r['ext_ns'] is not None],
            complete_request_ns=p['request_ns'], complete_result=p['complete_done'],
            complete_result_ns=p['result_ns'], rearm_ns=p['rearm_ns'], exit_ns=None,
            irq_overlap_ns=None, tail_ns=p['tail_ns'], budget=p['budget'],
            tx_descriptors=p['tx_desc'], rx_processed=p['rx_desc'],
            refill_attempts=p['refill'] + p['failed'], refill_success=p['refill'],
            flags=['synthetic'] + (['no_rearm_' + cause] if cause else [])),
            'not_observed', complete_request_ns='not_requested',
            complete_result='not_requested', complete_result_ns='not_requested',
            rearm_ns=cause))
    record = dict(replica=0, status='success', pair_id='p0', c0_polls=len(polls),
                  c0_tx_reclaimed=sum(p['tx_desc'] for p in samples),
                  c0_rx_processed=sum(p['rx_desc'] for p in samples),
                  c0_rx_refilled=sum(p['refill'] for p in samples),
                  c0_rx_refill_failed=sum(p['failed'] for p in samples),
                  complete_calls=sum(p['request_ns'] is not None for p in samples))
    return (manifest('eth-t0-model-01', ETH_T0, synthetic=True),
            dict(windows=[window(ref, record, synthetic=True)], tcp=[], poll=polls))


def fields(row, fixed, numeric):
    check(set(row) == set(fixed) | set(numeric), 'unexpected or missing field')
    for key in numeric:
        if row[key] is not None:
            count(row[key])
    for key in ('integrity', 'censored', 'continuous'):
        if row.get(key) is not None:
            check(type(row[key]) is bool, 'expected a boolean')
    allowed = {'not_measured', 'no_per_pdu_attribution', 'uncapped', 'no_pair', 'ambiguous',
               'socket_replaced', 'counter_regression', 'missing_tcp_counters',
               'ticks_exceed_interval', 'no_worker_coverage', 'not_applicable', 'short_window',
               'not_started'}
    missing = {key for key, value in row.items() if value is None and key != 'stop_reason'}
    check(set(row['missing_reason']) == missing
          and set(row['missing_reason'].values()) <= allowed, 'invalid missing reason')


def interval(row, prefix=''):
    start, end = row[prefix + 'start_ns'], row[prefix + 'end_ns']
    if start is None and end is None:
        return None
    if row.get('status') in STATUSES - {'success'} and end is None:
        return None
    check(start is not None and end is not None and start < end, 'invalid interval')
    return end - start


REF = ('session_id', 'run_id', 'window_id')


def validate_window(w, acquired, extended=False, ssh=False):
    extras = CASE_FIELDS if acquired else ()
    case_text = ('smb_status', 'percentile_method') if acquired else ()
    if ssh:
        case_text += ('application_protocol', 'direction')
        extras = [*extras, *SSH_NUMERIC]
        check(w['application_protocol'] == 'ssh' and w['direction'] in ('rx', 'bidir'),
              'unexpected SSH transfer')
        check(w['dashboard_p95_ns'] is None and w['dashboard_p99_ns'] is None,
              'unexpected SSH percentile')
        if w['dashboard_count']:
            check(w['dashboard_median_ns'] <= w['dashboard_max_ns'], 'SSH dashboard')
        check(all(w[key] is None for key in SSH_ABSENT) and w['nfs_offer_Bps'] == 0,
              'misattributed SMB or NFS bytes')
    if extended:
        case_text += k5_snapshots.EXTENSIONS
    fields(w, (*REF, *case_text, 'pair_id', 'status', 'stop_reason', 'irq', 'md_state', 'provider',
               'integrity', 'censored', 'storage', 'missing_reason'),
           (*WINDOW_FIELDS, *extras, 'replica', 'rx_budget', 'tx_credit', 'refill_credit', 'nfs_offer_Bps'))
    for field, regex in zip((*REF, 'pair_id'), (r's\d+', r'r\d+-\d+', 'w1', r'p\d+-\d+')):
        check(re.fullmatch(regex, w[field], re.ASCII), 'invalid pseudonym')
    check(w['replica'] is not None and w['status'] in STATUSES, 'invalid status')
    if w['status'] == 'success':
        check(w['stop_reason'] is None, 'success with stop reason')
    else:
        check(STOPS.get(w['stop_reason']) == w['status'], 'failure without reason')
    check(w['md_state'] in (None, 'idle', 'check') and w['provider'] is None, 'attribution')
    if w['irq'] is not None:
        check(isinstance(w['irq'], dict) and set(w['irq']) == {'30', '35', '37'}, 'unexpected IRQ')
    for key, value in (w['irq'] or {}).items():
        check(re.fullmatch('[0-9]{1,3}', key), 'IRQ vector')
        count(value)
    scopes = set()
    for x in w['storage']:
        check(x['scope'] in {'md', 'member0', 'member1'} - scopes, 'storage scope')
        scopes.add(x['scope'])
        check(x['port'] is None or (x['scope'] != 'md' and count(x['port']) < 4), 'local port')
        expected = reasons(dict(controller_id='pcie_7042', port=x['port'], scope=x['scope'],
                                read_sectors=count(x['read_sectors'])),
                           port='array' if x['scope'] == 'md' else 'unknown')
        check(x == expected, 'storage host or fields')
    if extended:
        k5_snapshots.validate(w)
    app_ns = interval(w)
    counter_ns = interval(w, 'counter_')
    if acquired:
        check(w['percentile_method'] == (None if ssh else 'nearest_rank'), 'dashboard method')
        check(w['worker_cpu_ns'] is None, 'unobserved attribution')
        check(w['smb_status'] in SMB_STATES | {None}, 'unrecognized transport status')
    if ssh and w['status'] == 'success':
        check(w['application_rx_bytes'] == w['planned_rx_bytes'] > 0
              and w['application_tx_bytes'] == w['planned_tx_bytes']
              and (w['application_tx_bytes'] > 0) == (w['direction'] == 'bidir'),
              'SSH transfer length mismatch')
    if acquired and not ssh and w['status'] == 'success':
        check(w['smb_status'] in ('complete', 'bench_cutoff'), 'SMB process status')
        check(w['smb_bytes'] == w['smb_verified_bytes'] and w['nfs_bytes'] == w['nfs_verified_bytes']
              and w['smb_bytes'] and w['nfs_bytes'] is not None, 'unverified useful bytes')
    if acquired and w['status'] == 'success':
        check(app_ns and counter_ns and w['irq'] and w['coverage_ns'] == w['useful_ns']
              and w['integrity'] is True and scopes == {'md', 'member0', 'member1'},
              'incomplete coverage')
        check(w['eth_first_send_ns'] <= w['eth_first_reply_ns'] <= w['start_ns']
              < w['end_ns'] <= w['eth_last_send_ns'] <= w['eth_last_reply_ns']
              and w['eth_first_uptime_ns'] < w['eth_last_uptime_ns'], 'Ethernet interval')
        check(w['counter_busy_ns'] == w['cpu_ns'] or
              (w['counter_busy_ns'] > counter_ns and w['cpu_ns'] is None), 'CPU ticks')
        check(ssh or w['nfs_offer_Bps'] != 0 or w['nfs_bytes'] == 0, 'SMB-only with NFS traffic')
    if w['cpu_ns'] is not None:
        check(counter_ns and (w['softirq_ns'] or 0) <= w['cpu_ns'] <= counter_ns, 'CPU time')
    if w['useful_ns'] is not None:
        check(w['useful_ns'] > 0 and (app_ns is None or w['useful_ns'] <= app_ns), 'useful time')
    for lo, hi in (('dashboard_p95_ns', 'dashboard_p99_ns'),
                   ('read_actual_bytes', 'read_max_bytes')):
        check(None in (w[lo], w[hi]) or w[lo] <= w[hi], 'measurement out of range')
    if w['dashboard_p95_ns'] is not None or w['dashboard_p99_ns'] is not None:
        check(w['dashboard_count'], 'missing dashboard count')


def validate(directory):
    """Closed B profiles. The simulator validates general K5 interoperability."""
    m, tables = read(directory)
    content = {k: v for k, v in m.items() if k != 'file_hashes'}
    if m['source_kind'] == 'modeled':
        check(encode([content, tables]) == encode(synthetic()), 'unexpected modeled data')
        return m, tables
    acquired = m['batch_id'] in RUNNERS
    ssh = m['batch_id'] == 'rx-01'
    expected = (bench_manifest(m['batch_id'], m['ethernet_sha' if ssh else 'samba_sha']) if acquired
                else manifest('historical-01', ETH))
    check(encode(content) == encode(expected), 'unexpected profile')
    check(set(tables) == {'windows', 'tcp'}, 'poll sample without timing probe')
    check(not ssh or not tables['tcp'], 'unobserved SSH sockets')
    windows, flows = set(), set()
    for w in tables['windows']:
        validate_window(w, acquired, 'snapshot_version' in m, ssh)
        if acquired:
            check(w['session_id'] == f"s{SESSIONS[m['batch_id']]}", 'wrong physical session')
        ref = tuple(w[k] for k in REF)
        check(ref not in windows, 'duplicate window')
        windows.add(ref)
    for t in tables['tcp']:
        fields(t, (*REF, 'flow_id', 'protocol', 'continuous', 'retrans_unit', 'missing_reason'),
               ('bytes_delta', 'retrans_delta', 'bytes_retrans', 'elapsed_ns', 'start_ns', 'end_ns'))
        ref = tuple(t[k] for k in REF)
        key = ref + (t['flow_id'],)
        check(ref in windows and key not in flows, 'orphan or duplicate flow')
        flows.add(key)
        check((t['protocol'], t['flow_id']) in {('SMB', 'f1'), ('NFS', 'f2')}
              and t['retrans_unit'] == 'segments', 'unknown flow or unit')
        if t['bytes_delta'] is not None:
            check(t['continuous'] is True and t['retrans_delta'] is not None
                  and t['bytes_retrans'] is not None and t['elapsed_ns']
                  and interval(t) in (None, t['elapsed_ns']), 'invalid TCP delta')
        else:
            check(all(t[key] is None for key in ('retrans_delta', 'bytes_retrans', 'elapsed_ns',
                                                'start_ns', 'end_ns')), 'partial TCP delta')
    return m, tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('fixture', 'historical', 'validate'))
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    if args.action == 'fixture':
        write(args.directory, *synthetic())
    elif args.action == 'historical':
        write(args.directory, manifest('historical-01', ETH), physical(historical()))
    m, tables = validate(args.directory)
    print(m['batch_id'], m['source_kind'], {k: len(v) for k, v in tables.items()})


if __name__ == '__main__':
    main()
