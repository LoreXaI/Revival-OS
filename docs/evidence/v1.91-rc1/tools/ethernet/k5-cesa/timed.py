#!/usr/bin/env python3
"""K5 timing extension. Fixed-READ plan, observations, interruptions and continuations."""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import tempfile

import preflight
import workers
import read_events
import k5_cases
import k5_export as k


BATCHES = {9: 'cesa-same-read-01', 10: 'cesa-same-read-02', 11: 'cesa-same-read-03'}
RESUME = 'd497e248fceb130cd8e413eab4e813a46e393c5aa89a91d11762f619525745b3'
RUNNER = 'b16c7905e0ae8058194a149ec63314d5991e08891140300710ebd3807d9d2d44'
PROBE = k.EVIDENCE / 'k5-exchange' / preflight.BATCH
EVENTS = {'encrypt', 'decrypt', 'encrypt-busy-fallback', 'decrypt-busy-fallback',
          'encrypt-transport-fallback', 'decrypt-transport-fallback', 'shape-fallback',
          'missing-driver', 'auth-rejected'}


def plan():
    rows = []
    for replica, loads in enumerate(((None, 8, 0), (0, 8, None), (8, None, 0)), 1):
        for offer in loads:
            arms = ('software', 'afalg')
            if (replica + (offer == 8)) % 2 == 0:
                arms = arms[::-1]
            rows.extend(dict(replica=replica, offer=offer, cap=122880, provider=a) for a in arms)
        rows.append(dict(replica=replica, offer=0, cap=131072, provider='software'))
    return rows


def schedule(session):
    k.check(session in BATCHES, 'unknown session')
    return [(i, info) for i, info in enumerate(plan(), 1)
            if session == 9 or (session == 10 and info['replica'] > 1 and info['offer'] != 0)
            or (session == 11 and info['offer'] == 0)]


def inventory(session, windows):
    rows = []
    for i, (original, info) in enumerate(schedule(session), 1):
        offer = {None: 'absent', 8: 'limited_8_MiB_s', 0: 'uncapped'}[info['offer']]
        status = windows[i-1]['status'] if i <= len(windows) else 'not_started'
        rows.append(dict(original=original, sequence=i, replica=info['replica'],
                         offer=offer, arm=info['provider'], read_max_bytes=info['cap'], status=status))
    return rows


def manifest(revision, session, windows):
    k.check(re.fullmatch('[a-f0-9]{40}', revision), 'expected results commit')
    batch = BATCHES[session]
    m = k.manifest(batch, k.ETH)
    m['inventory'] = inventory(session, windows)
    if session != 9:
        m['resume_sha256'] = RESUME
    m.update(dtb_sha=k.DTB, build_source='kernel_notes', guard_version=k.GUARD,
             missing_reason={}, profile=batch, extension='cesa-trial-1', fit_allowed=False,
             validation_only=False, snapshot_version=1, runner_sha256=RUNNER,
             samba_sha=revision, preflight_batch=preflight.BATCH,
             preflight_manifest_sha256=sha256((PROBE / 'manifest.json').read_bytes()).hexdigest(),
             clocksource='orion_clocksource', percentile_method='nearest_rank')
    m['units'].update(cpu_ticks='CLK_TCK', mem_available_kib='KiB', write_sectors='512 B',
                      rss_kib='KiB', observer_cpu_ns='ns')
    m['clock']['worker'] = 'nas-monotonic'
    return m


def operations(records):
    out = Counter()
    for r in records:
        name, size, n = r['event'], k.count(r['bytes']), k.count(r['count'])
        k.check(name in EVENTS and n and size <= 2**32-1 and (name, size) not in out,
                'invalid or duplicate backend event')
        out[name, size] = n
    return out


def assignment(info, receipt, proofs):
    """Classify full-size responses. The backend stream covers the whole connection."""
    arm, cap = info['provider'], info['cap']
    if not receipt:
        return None, None
    raw = operations(receipt['operations'])
    target = cap + 80
    full = k.count(receipt['read_full_completions_in_window'])
    success = raw['encrypt', target]
    fallback = sum(raw[event, target] for event in ('encrypt-transport-fallback',
                   'encrypt-busy-fallback', 'shape-fallback'))
    errors = any(event in ('missing-driver', 'auth-rejected') for event, size in raw)
    ref = proofs[arm == 'afalg']
    k.check(receipt['proof_reference'] == ref and receipt['trace_whole_connection'] is True
            and receipt['same_window_start'] is False
            and success == k.count(receipt['successful_encrypt_full_size'])
            and fallback == k.count(receipt['full_size_fallbacks']), 'trace summary mismatch')
    provider = None
    if arm == 'software' and not raw and full:
        provider = 'nettle_by_verified_process_configuration'
    if arm == 'afalg' and success >= full > 0 and not fallback and not errors:
        provider = 'cesa_for_observed_full_size'
    k.check(receipt['provider_actual'] == provider, 'inconsistent attribution')
    return provider, k.reasons(dict(
        provider_actual=provider, proof_reference=ref,
        proof_scope='selector_only' if cap == 131072 else 'same_selector_and_cap',
        trace_whole_connection=True, same_window_start=False,
        read_full_completions_in_window=full, successful_encrypt_full_size=success,
        full_size_fallbacks=fallback,
        operations=[dict(event=name, bytes=size, count=n) for (name,size),n in sorted(raw.items())]),
        'provider_incomplete_or_fallback')


def pair_id(session, info):
    group = 128 if info['cap'] == 131072 else {None: 1, 0: 0, 8: 8}[info['offer']]
    return f'p{session}{group}-{info["replica"]}'


def trial(session, index, info, evidence, worker, flows, timeout, reads):
    original = schedule(session)[index-1][0]
    return k.reasons(dict(
        sequence=index, original=original, attempt=2 if session == 11 and original == 5 else 1,
        arm=info['provider'], mode='timed', health_timeout_request=timeout,
        comparison='same_read' if info['cap'] == 122880 else 'granularity_control',
        provider_evidence=evidence, worker=worker, read_observation=reads,
        intersections=workers.intersections(worker['records'], flows)), 'not_observed',
        health_timeout_request='not_applicable', provider_evidence='guard_stop')


def guard_log(directory):
    events = k5_cases.lines(directory / 'events.jsonl')
    health, = [e['samples'] for e in events if e['marker'] == 'watcher-closed']
    markers = [dict(e, marker='guard-irq') for e in k5_cases.metadata(directory / 'irq-guard.json')]
    timeout = None
    for e in health:
        if e.get('failure'):
            k.check(timeout is None and e == health[-1] and e['failure'] == 'heartbeat-expired'
                    and e['error'] == 'TimeoutError', 'unrecognized health failure')
            timeout = k.count(e['request'])
            e = dict(e, sample=timeout)
        markers.append(dict(e, marker='guard-health'))
    events.extend(markers)
    events.sort(key=lambda e: e.get('client_s', float('inf')))
    return preflight.snapshots.observed({}, events, {})['markers'], timeout


def read_proof(directory, info, proofs, stop):
    path = directory / 'provider.json'
    if not path.exists() and not stop:
        raise ValueError('incomplete case without an explicit stop reason')
    raw = k5_cases.metadata(path) if path.exists() else None
    provider, evidence = assignment(info, raw, proofs)
    if evidence:
        trace = (directory / 'trace.txt').read_bytes()
        expected = Counter({f'{name} {size}'.encode('ascii'): n
                            for (name, size), n in operations(raw['operations']).items()})
        k.check((not trace or trace.endswith(b'\n')) and Counter(trace.splitlines()) == expected,
                'mismatched raw trace')
        summary = k5_cases.metadata(directory / 'read-summary.json')
        k.check(summary['actual_completed_lengths'].get(str(info['cap']), 0)
                == evidence['read_full_completions_in_window'], 'full READ count')
    return provider, evidence


def read_case(directory, index, info, proofs, session):
    meta = k5_cases.metadata(directory / 'case.json')
    k.check(meta['sequence'] == index and meta['provider_arm'] == info['provider']
            and meta['seconds'] == 60 and meta['read_max_bytes'] == info['cap']
            and meta['nfs_offer'] == info['offer'] and meta['replica'] == meta['pair'] == info['replica'],
            'case does not match the fixed plan')
    markers, timeout = guard_log(directory)
    stop = 'heartbeat_expired' if timeout else None
    if stop:
        k.check(k5_cases.metadata(directory / 'attempt.json')['status'] == 'interrupted',
                'heartbeat failure without interrupted case')
    provider, evidence = read_proof(directory, info, proofs, stop)
    if not provider and not stop:
        stop = 'missing_telemetry'
    src = k5_cases.record(directory, session, stop, extended=True)
    src['pair_id'] = pair_id(session, info)
    src['snapshots']['markers'] = markers
    if timeout and not evidence:
        phase, = k5_cases.lines(directory / 'phases.jsonl')
        k.check(phase['smb']['status'] == 'interrupted' and phase['smb']['digest_match'] is None
                and not phase['nfs']['verified'], 'check interrupted verification')
        src['integrity'] = None
    if info['offer'] is None and (directory / 'tcp-1.json').exists():
        stream = k5_cases.metadata(directory / 'tcp-1.json')
        k.check(k.seconds(stream['start_s']) == src['start_ns'] and
                k.seconds(stream['end_s']) == src['end_ns'], 'SMB TCP coverage')
        src['tcp'] = {'smb': k.socket_delta(stream['points'], 'smb')}
    tables = k.physical([src])
    row = tables['windows'][0]
    worker = workers.load(directory)
    reads = read_events.extract(directory / 'read-timeline.csv', row)
    row['cesa_trial'] = trial(session, index, info, evidence, worker, tables['tcp'], timeout, reads)
    if provider:
        row['provider'] = provider
        del row['missing_reason']['provider']
    return tables


def references():
    probes = preflight.validate(PROBE)['windows'][-3:]
    return [p['cesa_trial']['provider_evidence']['proof_sha256'] for p in probes]


def reduce_cases(source, session):
    proofs = references()
    entries = schedule(session)
    meta = k5_cases.metadata(source / 'run.json')
    k.check(meta['seconds'] == 60 and meta['preflight_proofs'] == proofs
            and k.encode(meta['plan']) == k.encode([row for _, row in entries]), 'plan mismatch')
    k.check(k5_cases.metadata(source / 'cleanup.json')['verified'] is True, 'cleanup')
    output = dict(windows=[], tcp=[])
    for i, directory in enumerate(sorted(source.glob('case-*')), 1):
        k.check(directory.name == f'case-{i:02d}' and i <= len(entries), 'unexpected case')
        tables = read_case(directory, i, entries[i-1][1], proofs, session)
        for key in output:
            output[key].extend(tables[key])
    return output


def validate_flow(t, row, protocol):
    numeric = ('bytes_delta', 'retrans_delta', 'bytes_retrans', 'elapsed_ns', 'start_ns', 'end_ns')
    k.fields(t, (*k.REF, 'flow_id', 'protocol', 'continuous', 'retrans_unit', 'missing_reason'), numeric)
    k.check(all(t[key] == row[key] for key in k.REF) and t['protocol'] == protocol
            and t['flow_id'] == ('f1' if protocol == 'SMB' else 'f2')
            and t['retrans_unit'] == 'segments', 'unexpected flow')
    if t['bytes_delta'] is not None:
        k.check(t['continuous'] and all(t[key] is not None for key in numeric)
                and k.interval(t) == t['elapsed_ns'], 'TCP delta')
    else:
        k.check(all(t[key] is None for key in numeric), 'partial flow')


def check_base(row, flows, session, i, proofs, info, worker_ns=None):
    observed = dict(row)
    x = observed.pop('cesa_trial')
    actual, evidence = assignment(info, x['provider_evidence'], proofs)
    k.check(row['provider'] == actual and (actual or row['status'] != 'success'), 'provider mismatch')
    k.check((actual is None) == ('provider' in row['missing_reason']), 'provider reason')
    if actual:
        observed.update(provider=None, missing_reason=dict(row['missing_reason'], provider='no_per_pdu_attribution'))
    k.check(observed['worker_cpu_ns'] == worker_ns, 'worker CPU attribution')
    if worker_ns is not None:
        k.check('worker_cpu_ns' not in observed['missing_reason'], 'worker coverage reason')
        observed.update(worker_cpu_ns=None, missing_reason=dict(observed['missing_reason'],
                                                               worker_cpu_ns='no_worker_coverage'))
    k.validate_window(observed, True, True)
    k.check((row['session_id'], row['run_id'], row['window_id']) == (f's{session}', f'r{session}-{i}', 'w1')
            and row['replica'] == info['replica'] and row['read_max_bytes'] == info['cap']
            and row['nfs_offer_Bps'] == {None: 0, 8: 8*k.MIB, 0: None}[info['offer']]
            and row['pair_id'] == pair_id(session, info) and row['initial']['planned_ns'] == 60*k.NS,
            'window plan')
    if row['status'] == 'success':
        k.check(row['read_actual_bytes'] == row['negotiated_read_bytes'] == info['cap']
                and row['useful_ns'] == 60*k.NS, 'incomplete READ exposure')
    for flow, protocol in zip(flows, ('SMB',) if info['offer'] is None else ('SMB', 'NFS'), strict=True):
        validate_flow(flow, row, protocol)
    return evidence


def check_row(row, flows, session, i, proofs):
    x = row['cesa_trial']
    info = schedule(session)[i-1][1]
    evidence = check_base(row, flows, session, i, proofs, info)
    timeout = x['health_timeout_request']
    if timeout is not None:
        health = [marker for marker in row['markers'] if marker['marker'] == 'guard-health']
        k.check(k.count(timeout) == health[-1]['sample'] and health[-1]['nas_ns'] is None
                and row['stop_reason'] == 'heartbeat_expired' and row['integrity'] is None and evidence is None,
                'health timeout')
    else:
        k.check(row['status'] != 'guard_stop', 'unexplained guard stop')
    worker = workers.summarize(x['worker']['records'], x['worker'])
    reads = read_events.observation(x['read_observation'], row)
    if evidence:
        k.check(evidence['read_full_completions_in_window'] == reads['recv_ok']
                and reads['callback_bytes'] == reads['recv_ok'] * row['read_max_bytes'],
                'inconsistent full READ observation')
    expected = trial(session, i, info, evidence, worker, flows, timeout, reads)
    k.check(k.encode(expected) == k.encode(x), 'unexpected or inconsistent trial')


def validate(path):
    m, data = k.read(path)
    del m['file_hashes']
    session, = [s for s, name in BATCHES.items() if name == m['batch_id']]
    rows = data['windows']
    k.check(k.encode(m) == k.encode(manifest(m['samba_sha'], session, rows))
            and set(data) == {'windows', 'tcp'}, 'unexpected timed profile')
    proofs, entries = references(), schedule(session)
    k.check(0 < len(rows) <= len(entries) and all(w['status'] in ('success', 'timeout') for w in rows[:-1])
            and (len(rows) == len(entries) or rows[-1]['status'] not in ('success', 'timeout')), 'lost attempt')
    if session == 9:
        k.check(len(rows) == 5 and rows[-1]['cesa_trial']['health_timeout_request'] == 4, 's9 stop')
    start = 0
    for i, row in enumerate(rows, 1):
        if i > 1:
            k.check(rows[i-2]['end_ns'] <= row['start_ns'], 'application overlap')
        end = start + (1 if entries[i-1][1]['offer'] is None else 2)
        check_row(row, data['tcp'][start:end], session, i, proofs)
        start = end
    k.check(start == len(data['tcp']), 'orphan TCP flow')
    return data


def publish(path, tables, m, validator):
    k.check(not path.exists(), 'batch exists')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / m['batch_id']
        stage.mkdir()
        hashes = {}
        for table, rows in tables.items():
            name = table + '.jsonl'
            blob = b''.join(map(k.encode, rows))
            (stage / name).write_bytes(blob)
            hashes[name] = sha256(blob).hexdigest()
        (stage / 'manifest.json').write_bytes(k.encode(dict(m, file_hashes=hashes)))
        validator(stage)
        stage.rename(path)


def write(path, source, session, revision):
    tables = reduce_cases(source, session)
    publish(path, tables, manifest(revision, session, tables['windows']), validate)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', type=Path)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--session', type=int, choices=tuple(BATCHES))
    parser.add_argument('--samba-sha')
    args = parser.parse_args()
    if args.source:
        if not (args.session and args.samba_sha):
            parser.error('specify --session and --samba-sha')
        write(args.batch, args.source, args.session, args.samba_sha)
    print(args.batch.name, dict(Counter(w['status'] for w in validate(args.batch)['windows'])))
