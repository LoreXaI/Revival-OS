#!/usr/bin/env python3
"""Read only local B2 case files and emit allow-listed K5 records."""

import argparse
import math
from pathlib import Path

import k5_export as k
import k5_snapshots


def metadata(path):
    return k.decode(path.read_bytes())


def lines(path):
    return [k.decode(line) for line in path.read_bytes().splitlines()] if path.exists() else []


def dashboard(samples, start, end):
    selected = [s for s in samples if start <= s['start_s'] < end]
    values = sorted(round(s['ms'] * 10**6) for s in selected if s.get('ms') is not None)
    count = len(values)
    result = dict(dashboard_count=count, dashboard_errors=len(selected) - count)
    if count:
        for p in (95, 99):
            result[f'dashboard_p{p}_ns'] = values[math.ceil(count * p / 100) - 1]
    return result


def endpoints(phase, events):
    before, after = phase['before'], phase['after']
    result = k.counters(before, after)
    # This boot has a unique storage vector (7042) and crypto vector (CESA).
    result['irq'] = {'30': result.pop('irq_eth'),
                     '35': k.delta(before['irq']['storage'], after['irq']['storage']),
                     '37': k.delta(before['irq']['cesa'], after['irq']['cesa'])}
    result['counter_busy_ns'] = result['cpu_ns']
    if result['cpu_ns'] > result['counter_end_ns'] - result['counter_start_ns']:
        result['cpu_ns'] = None
    samples = [e for e in events if e['marker'] == 'ethernet-endpoint']
    k.check(len(samples) == 2, 'missing Ethernet endpoints')
    for prefix, sample, snapshot in zip(('first', 'last'), samples, (before, after)):
        k.check(sample['irq'] == snapshot['port_eth0']['irq'], 'Ethernet IRQ endpoints')
        result[f'eth_{prefix}_send_ns'] = k.seconds(sample['host_send_s'])
        result[f'eth_{prefix}_reply_ns'] = k.seconds(sample['client_s'])
        result[f'eth_{prefix}_uptime_ns'] = k.count(sample['nas_uptime_cs']) * 10**7
        result[f'counter_{prefix}_span_ns'] = k.seconds(snapshot['uptime_end'] - snapshot['uptime'])
    result['md_read_sectors'] = k.delta(before['array_stat'][2], after['array_stat'][2])
    k.check(result['md_read_sectors'] == phase.get('md_read_sectors', result['md_read_sectors'])
            and before['array_diskseq'] == after['array_diskseq'], 'MD snapshots')
    members = []
    for a, b in zip(before['members'], after['members'], strict=True):
        k.check(a['diskseq'] == b['diskseq'] and a['name'] == b['name'], 'changed member')
        members.append(dict(sectors=k.delta(a['stat'][2], b['stat'][2])))
    if 'member_read_sectors' in phase:
        k.check([m['sectors'] for m in members] == phase['member_read_sectors'], 'member reads')
    k.check(len(members) == 2, 'unexpected array')
    result['members'] = members
    return result


def application(phase, case, summary):
    start, end = phase['start'], phase['end']
    cut = min(end, start + phase['seconds'])
    elapsed = k.seconds(cut) - k.seconds(start)
    smb = phase['smb']
    k.check(smb['delivered_bytes'] == phase['smb_bytes'], 'SMB progress')
    nfs = phase.get('nfs')
    k.check((nfs is None) == (case['mode'] == 'smb-only'), 'NFS mode')
    k.check((nfs['delivered_bytes'] if nfs else 0) == phase['nfs_bytes'], 'NFS progress')
    verified = [smb['digest_match'], nfs['verified'] if nfs else True]
    short = smb['local_bytes'] < phase['smb_bytes']
    intact = None if None in verified else True
    if False in verified or short or smb['status'] == 'integrity_error':
        intact = False
    result = dict(
        start_ns=k.seconds(start), end_ns=k.seconds(end), elapsed_ns=elapsed,
        coverage_ns=elapsed if phase['status'] == 'observed' else None, integrity=intact,
        censored=smb['status'] == 'bench_cutoff', smb_status=smb['status'],
        smb_bytes=phase['smb_bytes'], nfs_bytes=phase['nfs_bytes'],
        smb_verified_bytes=min(phase['smb_bytes'], smb['local_bytes']) if smb['digest_match'] else None,
        nfs_verified_bytes=phase['nfs_bytes'] if not nfs or nfs['verified'] else None,
        smb_post_cutoff_bytes=max(0, smb['local_bytes'] - phase['smb_bytes']))
    pauses = [smb.get(key) for key in ('first_progress_s', 'max_between_progress_s', 'terminal_s')]
    if pauses[0] is not None and pauses[-1] is not None:
        result['smb_pause_ns'] = k.seconds(max(t for t in pauses if t is not None))
    if summary:
        k.check(summary['negotiated_read_bytes'] == case['read_max_bytes']
                and summary['ccm_cipher'] is True, 'READ or CCM mismatch')
        lengths = [int(size) for size, n in summary['actual_requested_lengths'].items() if n]
        if lengths:
            result['read_actual_bytes'] = max(lengths)
        result['pending_requests'] = summary['pending_requests']
        result['negotiated_read_bytes'] = summary['negotiated_read_bytes']
        if summary['first_read_us'] is not None:
            result['first_read_ns'] = summary['first_read_us'] * 1000
        if summary['inter_read_gaps_us']:
            result['max_read_gap_ns'] = max(summary['inter_read_gaps_us']) * 1000
    return result


def stop_reason(row):
    transport = row['smb_status']
    k.check(transport in k.SMB_STATES, 'unknown SMB outcome')
    if row['integrity'] is False:
        return 'integrity'
    if transport not in ('complete', 'bench_cutoff'):
        return transport
    if row['integrity'] is None:
        return 'missing_telemetry' if row['smb_bytes'] else 'no_progress'
    return None


def record(directory, session, stop=None, extended=False):
    case = metadata(directory / 'case.json')
    idx = k.count(case['sequence'])
    k.check(case['kernel_notes_sha256'] == k.C2_NOTES
            and (case['rx_usec'], case['tx_usec']) == (250, 0), 'C2 reference changed')
    offer, pair = case['nfs_offer'], case['pair']
    k.check(case['mode'] in {'mixed', 'smb-only'} and offer in (None, 0, 8)
            and (case['mode'] == 'smb-only') == (offer is None), 'unrecognized offer')
    pair_id = f'p{offer}-{k.count(pair)}' if pair else f'p1-{idx}'
    if session != 1:
        pair_id = f'p{session}' + pair_id[1:]
    row = dict(series=session, window=idx, replica=case['replica'] or 0,
               pair_id=pair_id, read_max_bytes=case['read_max_bytes'],
               nfs_offer=offer, rx_usec=case['rx_usec'], tx_usec=case['tx_usec'],
               status='success', tcp={}, acquired=True)
    phases = lines(directory / 'phases.jsonl')
    k.check(len(phases) <= 1, 'unexpected phase count')
    phase = phases[0] if phases else {}
    events = lines(directory / 'events.jsonl')
    if extended:
        row['snapshots'] = k5_snapshots.observed(phase, events, case)
    observed = phase.get('status') == 'observed'
    if not observed and not stop:
        raise ValueError(f'case {idx} incomplete, specify --stop for interrupted cases')
    if observed or all(phase.get(k) is not None for k in ('smb', 'start', 'end', 'smb_bytes',
                                                         'nfs_bytes', 'seconds')):
        summary = directory / 'read-summary.json'
        row.update(application(phase, case, metadata(summary) if summary.exists() else None))
        stop = stop or stop_reason(row)
        if observed:
            row.update(endpoints(phase, events))
        telemetry = directory / 'telemetry-1.json'
        if telemetry.exists():
            limit = min(phase['end'], phase['start'] + phase['seconds'])
            row.update(dashboard(metadata(telemetry), phase['start'], limit))
        if offer is not None:
            path = directory / 'tcp-1.json'
            stream = metadata(path) if path.exists() else {}
            if stream:
                k.check(stream['nfs_offer'] == offer and stream['start_s'] == phase['start']
                        and stream['end_s'] == phase['end'], 'TCP endpoints from another case')
            row['tcp'] = {p: k.socket_delta(stream.get('points', []), p) for p in ('smb', 'nfs')}
    if stop:
        if extended and 'start_ns' not in row:
            for marker in row['snapshots']['markers']:
                if marker['marker'] == 'begin':
                    row['start_ns'] = marker['client_ns']
                if marker['marker'] == 'end':
                    row['end_ns'] = marker['client_ns']
        row.update(stop_reason=stop, status=k.STOPS[stop])
    return row


HOLDOUT = [[256*1024, 8, 1, 60], [8*k.MIB, 8, 1, 60],
           [8*k.MIB, 0, 1, 60], [256*1024, 0, 1, 60]]


def check_run(profile, source):
    meta = metadata(source / 'run.json')
    k.check(meta['block'] == profile.rsplit('-', 1)[0] and meta['irq_vector'] == 30
            and meta['kernel_notes_sha256'] == k.C2_NOTES, 'wrong block or device profile')
    if profile == 'validation-01':
        k.check(meta['plan'] == HOLDOUT, 'prospective plan changed')
    return meta['plan']


def check_holdout(rows):
    # All four sessions use the same monotonic client and NAS boot.
    if len(rows) < len(HOLDOUT):
        k.check(rows and rows[-1]['status'] != 'success', 'missing holdout attempts')
    for batch in ('pause-02', 'threshold-01', 'threshold-replicate-01', 'rx-01'):
        _, prior = k.validate(k.EVIDENCE / 'k5-exchange' / batch)
        for key in ('end_ns', 'counter_end_ns'):
            bounds = [w[key] for w in prior['windows'] if w[key] is not None]
            starts = [w[key.replace('end', 'start')] for w in rows
                      if w.get(key.replace('end', 'start')) is not None]
            if bounds and starts:
                k.check(max(bounds) <= min(starts), 'overlapping holdout and prior data')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=sorted(set(k.RUNNERS) - {'rx-01'}))
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--samba-sha', required=True)
    parser.add_argument('--stop', nargs=2, action='append', metavar=('CASE', 'REASON'), default=[])
    args = parser.parse_args()
    stops = k.unique((int(idx), reason) for idx, reason in args.stop)
    k.check(set(stops.values()) <= set(k.STOPS), 'unknown stop reason')
    plan = check_run(args.profile, args.source)
    cases = sorted(args.source.glob('case-*'))
    rows = []
    for idx, case in enumerate(cases, 1):
        k.check(case.name == f'case-{idx:02d}', 'missing case or noncanonical case name')
        meta = metadata(case / 'case.json')
        k.check(idx <= len(plan) and plan[idx - 1] == [
            meta['read_max_bytes'], meta['nfs_offer'], meta['pair'], meta['seconds']]
            and meta['pair'] == meta['replica'], 'unexpected case or order')
        row = record(case, k.SESSIONS[args.profile], stops.pop(idx, None),
                     extended=args.profile != 'pause-01')
        k.check(row['window'] == idx, 'case number mismatch')
        rows.append(row)
    k.check(not stops, 'stop for unknown case')
    if args.profile == 'validation-01':
        check_holdout(rows)
    k.write(args.destination, k.bench_manifest(args.profile, args.samba_sha), k.physical(rows))


if __name__ == '__main__':
    main()
