#!/usr/bin/env python3
"""K5 v1 provider probes only. No duration or timing inference from guard samples."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import k5_export as k
import k5_snapshots as snapshots


BATCH = 'cesa-preflight-01'
REDUCER = 'da190312849fe39d6e86ddecd2ce4714d5e85a77b2c4574b6672c04196c2f91d'
RUNNERS = {
    6: '5b041f47d75e5daaa5a829a3a74e1daf77e51c360469f2162531f32fda6c6c42',
    7: '97bb90b04f32d6c2e5e78741fbecac9b411d57cb0e52738ab26379ba5a84be4a',
    8: '5ae940e1c7118bf946057994df4c07db5c6044e92206939f71e82d52b5f40d06',
}
# Session, case ordinal, selector, cap KiB, trial number under that selector, failure.
PLAN = (
    (6, 1, 'software', 120, 1, 'worker_query_exit_1'),
    (7, 1, 'software', 120, 2, None),
    (7, 2, 'afalg', 120, 1, 'worker_check_exit_1'),
    (8, 1, 'software', 120, 3, None),
    (8, 2, 'afalg', 120, 2, None),
    (8, 3, 'afalg', 128, 1, None),
)
SIZE = 16 * k.MIB


def read(path):
    return k.decode(path.read_bytes())


def histogram(obj):
    k.check(type(obj) is dict and obj, 'missing wire histogram')
    for key, n in obj.items():
        k.check(re.fullmatch('[1-9][0-9]{0,5}', key) and k.count(n) > 0, 'bad histogram')
    return obj


def evidence(arm, cap, inbound, control, provider, digest):
    """Expected full/residue counts for this fixed, verified preflight only."""
    full, residue = divmod(SIZE, cap)
    wire = {str(cap + 80): full}
    if residue:
        wire[str(residue + 80)] = 1
    k.check(not set(wire).intersection(inbound) and not set(wire).intersection(control),
            'ambiguous data length')
    backend = arm == 'afalg'
    k.check(provider in ('nettle', 'cesa') and (backend or provider == 'nettle'),
            'unsupported provider evidence')
    k.check(re.fullmatch('[a-f0-9]{64}', digest), 'invalid proof digest')
    offload = provider == 'cesa'
    ops = sum(wire.values())
    total = sum(int(n)*count for n, count in wire.items())
    # This candidate is accepted only after an exact trace and receipt check below.
    return k.reasons(dict(
        evidence='backend_and_wire' if backend else 'environment_and_binary',
        provider_actual=provider, proof_sha256=digest,
        env_verified=True, binary_verified=True, isolated=True,
        verified_bytes=SIZE, transform_overhead_bytes=52,
        message_bytes_histogram=wire, server_control_bytes_histogram=histogram(control),
        client_message_bytes_histogram=histogram(inbound),
        data_cesa_ops=ops if offload else 0,
        data_cesa_message_bytes=total if offload else 0,
        data_shape_fallback_ops=ops if backend and not offload else 0,
        data_shape_fallback_message_bytes=total if backend and not offload else 0,
        control_encrypt_ops=sum(control.values()) if backend else None,
        client_decrypt_ops=sum(inbound.values()) if backend else None,
        trace_matches=True if backend else None), 'software_no_positive_trace')


def verify_get(case, arm, cap):
    item = read(case / 'proof.json')
    wire, receipt = item['wire'], item['proof']
    ev = evidence(arm, cap, wire['client_message_bytes_histogram'],
                  wire['server_control_bytes_histogram'], receipt['provider_actual'],
                  sha256((case / 'proof.json').read_bytes()).hexdigest())
    k.check(wire['direction'] == 'nas-to-client' and wire['single_read_geometry_matches'] is True
            and wire['transform_overhead_bytes'] == ev['transform_overhead_bytes']
            and wire['read_cap_bytes'] == receipt['read_cap_bytes'] == cap
            and wire['verified_bytes'] == receipt['verified_bytes'] == SIZE
            and wire['message_bytes_histogram'] == ev['message_bytes_histogram'], 'wire mismatch')
    k.check(receipt['arm'] == arm and receipt['synthetic'] is False
            and all(receipt[key] is True for key in ('wire_matches', 'env_verified',
                                                     'binary_verified', 'isolated'))
            and receipt['provider_missing_reason'] is None
            and receipt['trace_matches'] is ev['trace_matches']
            and receipt['provider_actual'] == ev['provider_actual']
            and receipt['evidence'] == ev['evidence'], 'missing attribution')
    for key in ('ops', 'message_bytes'):
        k.check(receipt['cesa_' + key] == ev['data_cesa_' + key]
                and receipt['fallback_' + key] == ev['data_shape_fallback_' + key],
                'data accounting mismatch')
    expected = Counter()
    if arm == 'afalg':
        data_event = 'encrypt' if ev['data_cesa_ops'] else 'shape-fallback'
        for event, key in ((data_event, 'message_bytes_histogram'),
                           ('encrypt', 'server_control_bytes_histogram'),
                           ('decrypt', 'client_message_bytes_histogram')):
            for size, n in ev[key].items():
                expected[f'{event} {size}'.encode('ascii')] += n
    raw = (case / 'trace.txt').read_bytes()
    k.check((not raw or raw.endswith(b'\n')) and Counter(raw.splitlines()) == expected,
            'backend events disagree with the observed framing')
    return ev


def guard_markers(case):
    closures = [k.decode(line) for line in (case / 'events.jsonl').read_bytes().splitlines()]
    health, = [e['samples'] for e in closures if e['marker'] == 'watcher-closed']
    samples = [dict(e, marker='guard-irq') for e in read(case / 'irq-guard.json')]
    samples.extend(dict(e, marker='guard-health') for e in health)
    samples.sort(key=lambda e: e['client_s'])
    return snapshots.observed({}, samples + closures, {})['markers']


def probe(plan, ev, markers):
    session, ordinal, arm, kib, attempt, reason = plan
    cap = kib * 1024
    k.check((reason is None) == (ev is not None), 'unexpected evidence coverage')
    if ev is not None:
        ev = evidence(arm, cap, ev['client_message_bytes_histogram'],
                      ev['server_control_bytes_histogram'], ev['provider_actual'], ev['proof_sha256'])
    w = k.window(dict(session_id=f's{session}', run_id=f'r{session}-{ordinal}', window_id='w1'),
                 dict(replica=0, pair_id=f'p{session}-{ordinal}', read_max_bytes=cap,
                      md_state='idle', status='missing_telemetry' if reason else 'success',
                      stop_reason=reason))
    del w['missing_reason']
    w.update(nfs_offer_Bps=0, guard_markers=markers,
             cesa_trial=k.reasons(dict(mode='probe', arm=arm, sequence=ordinal, attempt=attempt,
                                       runner_sha256=RUNNERS[session], provider_evidence=ev),
                                  provider_evidence='observer_failed', runner_sha256='not_recorded'))
    if ev:
        w.update(rx_usec=250, tx_usec=0, smb_bytes=SIZE, smb_verified_bytes=SIZE, integrity=True, censored=False,
                 nfs_bytes=0, nfs_verified_bytes=0, provider=ev['provider_actual'],
                 read_actual_bytes=cap)
    return k.reasons(w, 'not_timed', provider='observer_failed', smb_bytes='observer_failed',
                     smb_verified_bytes='observer_failed', read_actual_bytes='observer_failed',
                     integrity='observer_failed', nfs_bytes='not_applicable',
                     nfs_verified_bytes='not_applicable')


def reduce_cases(sources):
    rows = []
    for plan in PLAN:
        session, ordinal, arm, kib, _, reason = plan
        base = sources[session - 6]
        case = base / f'case-{ordinal:02d}'
        meta = read(case / 'case.json')
        k.check(read(base / 'cleanup.json')['verified'] is True and meta['arm'] == arm
                and meta['cap'] == kib * 1024 and meta['md_state'] == 'idle', 'case scope')
        if reason:
            err = read((base if session == 6 else case) / 'preflight-failure.json')
            expected = ('worker identification query exited 1 during software framing GET'
                        if session == 6 else 'provider worker check exited 1 in the AFALG framing GET')
            k.check(err['reason'] == expected and err['status'] == 'observer_failed' and err['cleanup_verified'] is True
                    and err['runner_sha256'] == RUNNERS[session]
                    and not (case / 'proof.json').exists(), 'unverified interruption')
            ev = None
        else:
            ev = verify_get(case, arm, kib * 1024)
        rows.append(probe(plan, ev, guard_markers(case)))
    return rows


def manifest():
    m = k.manifest(BATCH, k.ETH)
    m.update(dtb_sha=k.DTB, build_source='kernel_notes', guard_version=k.GUARD,
             missing_reason={}, profile=BATCH, extension='cesa-trial-1', fit_allowed=False,
             timing_eligible=False, samba_sha='084482a4da938dd4358e1c923d5ccde76d25c54e',
             reducer_sha256=REDUCER, clocksource='orion_clocksource',
             s8_wire_sha256='46a048b7b42e51eaacd40e593b357730afaaeab91a644c6399e6c584ed78f5ef',
             s8_launcher_sha256='9c384eca7f5ab2e99077823c0587192f6609dde32047cb56fe5773acbde12a64')
    return m


def validate(path):
    m, data = k.read(path)
    del m['file_hashes']
    k.check(k.encode(m) == k.encode(manifest()) and set(data) == {'windows', 'tcp'}
            and not data['tcp'], 'unexpected protocol probe manifest')
    for plan, row in zip(PLAN, data['windows'], strict=True):
        markers = row['guard_markers']
        snapshots.validate(dict(initial=snapshots.observed({}, [], {})['initial'],
                                markers=markers, cache_after=None, before=None, after=None,
                                status='missing_telemetry'))
        k.check([e['marker'] for e in markers[-2:]] == ['irq-watcher-closed', 'watcher-closed']
                and all(e['rc'] == 0 for e in markers[-2:])
                and all(e['marker'] in ('guard-irq', 'guard-health') for e in markers[:-2]),
                'guard receipts')
        ev = row['cesa_trial']['provider_evidence']
        k.check(k.encode(row) == k.encode(probe(plan, ev, markers)), 'unexpected probe fields')
    return data


def write(path, rows):
    k.check(not path.exists(), 'batch exists')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / BATCH
        stage.mkdir()
        files = {'windows.jsonl': b''.join(map(k.encode, rows)), 'tcp.jsonl': b''}
        for name, blob in files.items():
            (stage / name).write_bytes(blob)
        hashes = {name: sha256(blob).hexdigest() for name, blob in files.items()}
        (stage / 'manifest.json').write_bytes(k.encode(dict(manifest(), file_hashes=hashes)))
        validate(stage)
        stage.rename(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('batch', type=Path)
    parser.add_argument('--sources', nargs=3, type=Path, metavar=('S6', 'S7', 'S8'))
    args = parser.parse_args()
    if args.sources:
        write(args.batch, reduce_cases(args.sources))
    print(BATCH, dict(Counter(w['status'] for w in validate(args.batch)['windows'])))
