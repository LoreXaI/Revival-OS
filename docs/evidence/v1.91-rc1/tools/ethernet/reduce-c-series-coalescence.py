#!/usr/bin/env python3
"""Recompute the published coalescence summary from anonymous window data."""

import csv
from pathlib import Path
from statistics import median
import sys


DATA = Path(__file__).resolve().parents[2] / 'smb-server-data' / 'ethernet-c-series'
METRICS = (
    'irq_per_mib', 'c0_polls_per_mib', 'mac_tx_frames_per_irq', 'cpu_ms_mib',
    'softirq_ms_mib', 'total_mib_s', 'smb_mib_s', 'smb_max_pause_s',
    'dashboard_p95_ms', 'dashboard_p99_ms',
)


def read(name):
    with (DATA / name).open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def reduce_rows(windows, sockets):
    pairs = {(row['series'], row['window'], row['service']): row for row in sockets}
    if len(pairs) != len(sockets) or len(sockets) != 2 * len(windows):
        raise ValueError('expected one SMB pair and one NFS pair per window')
    for series in dict.fromkeys(row['series'] for row in windows):
        entries = [row for row in windows if row['series'] == series]
        [(rx, tx)] = {(row['rx_usecs'], row['tx_usecs']) for row in entries}
        if [row['nfs_offer'] for row in entries] != ['8', '0', '0', '8', '8', '0']:
            raise ValueError(f'wrong window order in series {series}')
        for offer in ('8', '0'):
            rows = [row for row in entries if row['nfs_offer'] == offer]
            values = dict(series=series, rx_usecs=rx, tx_usecs=tx, nfs_offer=offer, windows=len(rows))
            for key in METRICS:
                values[key] = round(median(float(row[key]) for row in rows), 3)
            for key in ('dashboard_count', 'dashboard_errors'):
                values[key] = sum(int(row[key]) for row in rows)
            values['cold_windows'] = sum(row['cold_start'] == 'True' for row in rows)
            for service in ('smb', 'nfs'):
                samples = [pairs.pop((series, row['window'], service)) for row in rows]
                if any((row['rx_usecs'], row['tx_usecs'], row['nfs_offer']) != (rx, tx, offer) for row in samples):
                    raise ValueError(f'mismatched TCP pair in series {series}')
                rates = [int(row['total_retrans']) * 2**20 / int(row['bytes_sent']) for row in samples]
                values[f'{service}_tcp_samples'] = len(rates)
                values[f'{service}_retrans_per_tcp_mib'] = round(median(rates), 3)
            yield values


def main():
    rows = list(reduce_rows(read('coalescence-windows.tsv'), read('tcp-windows.tsv')))
    writer = csv.DictWriter(sys.stdout, list(rows[0]), delimiter='\t', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
