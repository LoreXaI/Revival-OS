#!/usr/bin/env python3
"""Offline RX/bidirectional SSH observations. No SMB attribution."""

import argparse
from pathlib import Path
from statistics import median

import k5_cases
import k5_export as k
import k5_snapshots


def transfer(src, samples, stop=None):
    mode = src['mode']
    k.check(mode in ('rx', 'bidir'), 'unexpected direction')
    seq = 1 if mode == 'rx' else 2
    if src['status'] != 'observed' and stop is None:
        raise ValueError('incomplete transfer, include the recorded reason with --stop')
    row = dict(series=k.SESSIONS['rx-01'], window=seq, pair_id=f'p4-{seq}', replica=0,
               status='success', acquired=True, application_protocol='ssh',
               direction=mode, start_ns=src.get('start_ns'), end_ns=src.get('end_ns'),
               planned_rx_bytes=src['planned_rx_bytes'], planned_tx_bytes=src['planned_tx_bytes'],
               application_rx_bytes=src.get('rx_bytes'), application_tx_bytes=src.get('tx_bytes'),
               integrity=src.get('digest_verified'), rx_usec=250, tx_usec=0, tcp={})
    # The runner stores client bounds in the transfer record, not the event journal.
    events = samples[:1]
    for name, field in (('begin', 'start_ns'), ('end', 'end_ns')):
        if src.get(field) is not None:
            events.append(dict(marker=name, client_ns=src[field]))
    events.extend(samples[1:])
    if src.get('closed_ns') is not None:
        events.append(dict(marker='closed', client_ns=src['closed_ns']))
    row['snapshots'] = k5_snapshots.observed(src, events, {})
    if None not in (row['start_ns'], row['end_ns']):
        row['elapsed_ns'] = k.delta(row['start_ns'], row['end_ns'])
    if 'dashboard' in src:
        latencies = [round(s['ms'] * 10**6) for s in src['dashboard'] if s.get('ms') is not None]
        row.update(dashboard_count=len(latencies), dashboard_errors=len(src['dashboard']) - len(latencies))
        if latencies:
            row.update(dashboard_median_ns=round(median(latencies)), dashboard_max_ns=max(latencies))
    if src.get('elapsed_s') is not None:
        row['transfer_ns'] = k.seconds(src['elapsed_s'])
    if src.get('before') and src.get('after') and len(samples) == 2:
        row.update(k5_cases.endpoints(src, samples))
    if stop:
        row.update(stop_reason=stop, status=k.STOPS[stop])
    else:
        row.update(coverage_ns=row['elapsed_ns'], censored=False)
    return row


def preflight(source):
    phase = k5_cases.metadata(source / 'preflight.json')
    k.check(phase['mode'] == 'rx' and phase['status'] == 'preflight_failed'
            and phase['stop_reason'] == 'endpoint_ssh_exit_255_before_transfer'
            and phase['cleanup_verified'] is True
            and all(phase[key] is None for key in ('before', 'after', 'start_ns', 'end_ns',
                                                   'rx_bytes', 'tx_bytes', 'digest_verified')),
            'unexpected RX precondition')
    health = k5_cases.metadata(source / 'health.json')
    # No global journal order across the two guards. Merge by the host receipt clock.
    events = [dict(e, marker='guard-irq') for e in k5_cases.metadata(source / 'irq-guard.json')]
    events.extend(dict(e, marker='guard-health') for e in health['rows'])
    events.sort(key=lambda e: e['client_s'])
    events.extend(k5_cases.lines(source / 'events.jsonl'))
    events.append(dict(marker='watcher-closed', rc=health['rc']))
    return dict(series=k.SESSIONS['rx-01'], window=0, pair_id='p4-0', replica=0,
                status='precondition_failed', stop_reason=phase['stop_reason'], acquired=True,
                application_protocol='ssh', direction='rx', tcp={}, rx_usec=250, tx_usec=0,
                snapshots=k5_snapshots.observed(phase, events, {}))


def records(source, stops):
    samples = [e for e in k5_cases.lines(source / 'events.jsonl')
               if e['marker'] == 'ethernet-endpoint']
    for mode in ('rx', 'bidir'):
        path = source / f'{mode}.json'
        if not path.exists():
            continue
        src = k5_cases.metadata(path)
        k.check(src['mode'] == mode, 'case direction mismatch')
        count = int(bool(src.get('before'))) + int(bool(src.get('after')))
        yield transfer(src, samples[:count], stops.pop(mode, None))
        del samples[:count]
    k.check(not samples and not stops, 'unmatched SSH endpoints or interruption')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--ethernet-sha', required=True)
    parser.add_argument('--preflight', type=Path, required=True)
    parser.add_argument('--stop', nargs=2, action='append', metavar=('MODE', 'REASON'), default=[])
    args = parser.parse_args()
    stops = k.unique(args.stop)
    k.check(set(stops.values()) <= set(k.STOPS), 'unknown stop reason')
    k.write(args.destination, k.bench_manifest('rx-01', args.ethernet_sha),
            k.physical([preflight(args.preflight), *records(args.source, stops)]))


if __name__ == '__main__':
    main()
