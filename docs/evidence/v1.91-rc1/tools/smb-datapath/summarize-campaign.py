#!/usr/bin/env python3
"""Reduce isolated physical Samba windows to public metrics."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / 'compute'), str(HERE / 'timeline')]
from reduce import check, series
from reduce_timeline import reduce

MIB = 2 ** 20
NS = 10 ** 9
MESSAGE = 8 * MIB + 80


def summarize(run, phase, mode, window):
    start = round(phase['start'] * NS)
    stop = start + round(phase['seconds'] * NS)
    data = reduce(run / f'read-{window}.csv', start, stop)
    smb = phase['smb']
    check(phase['status'] == 'observed' and phase['name'] in ('S','D'), 'unverified window')
    check(smb['digest_match'] and data['delivered'] == phase['smb_bytes']
          and data['max_read'] == [8 * MIB], 'client size or integrity mismatch')
    nfs = phase.get('nfs')
    check(nfs['verified'] if phase['name'] == 'D' else nfs is None, 'NFS integrity or scope mismatch')
    good = [item for item in data['requests'] if item.get('returned') == 8 * MIB and not item['status']]
    task = series([json.loads(line) for line in (run/f'workers-{window}.jsonl').read_text().splitlines()])
    stats = phase['stats']
    mb = (phase['smb_bytes'] + phase['nfs_bytes']) / MIB
    softirq = stats['cpu_ms']['softirq']
    row = {
        'mode': mode, 'workload': phase['name'], 'window_s': phase['seconds'],
        'smb_mib_s': phase['smb_mib_s'], 'nfs_mib_s': phase['nfs_mib_s'],
        'smb_completed_bytes': phase['smb_bytes'], 'nfs_verified_bytes': phase['nfs_bytes'],
        'first_read_s': (good[0]['recv_us'] - good[0]['submitted_us'])/1e6 if good else None,
        'max_sink_gap_s': smb['max_between_progress_s'],
        'read_lengths_bytes': sorted({item['length'] for item in data['requests']}),
        'full_read_responses': len(good), 'outstanding_at_end': len(data['unresolved']),
        'credit_blocks': data['blocked_checks'], 'bench_status': smb['status'],
        'sampled_worker_cpu_ms': task['paired_group_cpu_ms'],
        'peak_worker_rss_kib': max((p['sampled_maxima'].get('VmRSS') or 0
                                    for p in task['processes']), default=None),
        'global_interval_s': stats['interval_s'], 'global_cpu_ms': stats['busy_ms'],
        'global_cpu_ms_per_aggregate_mib': stats['busy_ms']/mb,
        'global_softirq_ms': softirq, 'global_softirq_ms_per_aggregate_mib': softirq/mb,
        'nfsd_cpu_ms': stats['nfsd']['matched_ms'],
        'irq_eth': stats['irq']['eth'], 'irq_storage': stats['irq']['storage'],
        'irq_cesa': stats['irq']['cesa'], 'array_read_sectors': phase['md_read_sectors'],
        'available_kib_before': phase['before']['mem_available_kib'],
        'available_kib_after': phase['after']['mem_available_kib'],
        'soc_c_before': phase['before']['soc_c'], 'soc_c_after': phase['after']['soc_c'],
    }
    tx = run/f'tx-{window}.csv'
    aead = run/f'aead-{window}.csv'
    if tx.is_file() and aead.is_file():
        with tx.open() as f:
            bulk = [[r[0], *map(int, r[1:])] for r in csv.reader(f) if r and int(r[2]) == MESSAGE]
        with aead.open() as f:
            calls = [tuple(map(int, r)) for r in csv.reader(f) if r and int(r[3]) == MESSAGE]
        check(bulk and len(bulk) == len(calls) and len({r[0] for r in bulk}) == 1
              and all(r[3] == 0 for r in bulk) and all(r[5] == 0 for r in calls),
              'unmeasured or failed large transformations')
        # After the client cutoff there can be encrypted responses not delivered.
        # Per-call medians refer to all captured successful full transformations.
        row['full_tx_gnutls_or_nettle'] = {
            'route': bulk[0][0], 'calls': len(calls),
            'median_api_thread_cpu_ms': median(r[2]/1e6 for r in calls),
            'median_api_elapsed_ms': median((r[1]-r[0])/1e6 for r in calls),
            'copied_message_bytes_per_call': None if bulk[0][0] == 'stock' else median(r[4] for r in bulk),
            'peak_temp_bytes_per_call': None if bulk[0][0] == 'stock' else max(r[6] for r in bulk),
            'allocation_calls_per_call': None if bulk[0][0] == 'stock' else median(r[5] for r in bulk),
            'median_gather_cpu_ms': None if bulk[0][0] != 'gather' else median(r[13]/1e6 for r in bulk),
            'median_provider_cpu_ms': None if bulk[0][0] == 'stock' else median(r[14]/1e6 for r in bulk),
            'median_scatter_and_cleanup_cpu_ms': None if bulk[0][0] != 'gather' else median(r[15]/1e6 for r in bulk),
        }
    return row


def window_rows(run):
    params = json.loads((run/'run.json').read_text())
    cleanup = json.loads((run/'cleanup.json').read_text())
    check(cleanup['verified'] and cleanup['production_listener_unchanged'], 'unverified cleanup')
    plan = params.get('plan') or [(params['variant'], arm) for arm in params['order']]
    phases = [json.loads(line) for line in (run/'phases.jsonl').read_text().splitlines()]
    check(len(phases) == len(plan), 'incomplete plan')
    result = []
    for window, (phase, (mode, workload)) in enumerate(zip(phases, plan), 1):
        check(phase['name'] == workload, 'workload mismatch')
        record = summarize(run, phase, mode, window)
        if params.get('nfs_offer_mib_s'):
            record['nfs_offer_mib_s'] = params['nfs_offer_mib_s']
        result.append(record)
    return result


def paired_rows(rows):
    check(len(rows) % 2 == 0, 'unpaired trial')
    fields = ('smb_mib_s', 'nfs_mib_s', 'first_read_s', 'max_sink_gap_s',
              'peak_worker_rss_kib', 'global_cpu_ms_per_aggregate_mib',
              'global_softirq_ms_per_aggregate_mib', 'array_read_sectors')
    result = []
    for index in range(0, len(rows), 2):
        pair = rows[index:index + 2]
        stock, stream = sorted(pair, key=lambda row: row['mode'])
        check(stock['mode'] == 'stock-clean' and stream['mode'] == 'stream32-clean'
              and all(stock.get(key) == stream.get(key)
                      for key in ('workload', 'window_s', 'nfs_offer_mib_s')), 'different trial conditions')
        result.append({
            'pair': index // 2 + 1,
            'order': [row['mode'] for row in pair],
            'workload': stock['workload'],
            'nfs_offer_mib_s': stock.get('nfs_offer_mib_s', 0),
            'delta_stream_minus_stock': {
                key: (stream[key] - stock[key] if None not in (stream[key], stock[key]) else None)
                for key in fields
            },
            'irq_s_stream_minus_stock': {
                key: stream[key]/stream['global_interval_s'] - stock[key]/stock['global_interval_s']
                for key in ('irq_eth', 'irq_storage', 'irq_cesa')
            },
        })
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pairs', action='store_true')
    parser.add_argument('paths', nargs='+', type=Path)
    args = parser.parse_args()
    rows = [row for path in args.paths for row in window_rows(path)]
    print(json.dumps(paired_rows(rows) if args.pairs else rows, indent=2))
