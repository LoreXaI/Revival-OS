#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile successful lots with host syscall counts. No CESA estimates."""
import csv
from pathlib import Path
import sys

out = Path(sys.argv[1])


def rows(name):
    with (out / (name + '.csv')).open(newline='') as f:
        return [{k: int(v) if v.isdigit() else v for k, v in r.items()}
                for r in csv.DictReader(f)]


def check(ok, label):
    if not ok:
        raise ValueError(label)


M = 8388688
sizes = (32, 64, 96, 120, 128)
software = rows('host')
check(software == rows('arm'), 'host and ARM Nettle disagreement')
afalg = rows('afalg')
check(len(software) == len(afalg) == 21 * len(sizes), 'coverage')
checks = rows('checks')
traces = rows('syscalls')
check(len(checks) == 3 * len(sizes) and len(traces) == 2 * len(sizes), 'missing run')
result = []
for k in sizes:
    b = k * 1024
    local = [r for r in checks if r['batch_B'] == b]
    expected = {('host', 'host-aesni'), ('arm926', 'nettle'), ('host', 'nettle')}
    check({(r['target'], r['provider']) for r in local} == expected, 'test paths')
    for r in local:
        check([r['known_answers'], r['differentials'], r['declines'], r['aborts']]
              == [2, 21, 16, 6], 'functional suite')
        check([r['changed_before_cancel_B'], r['discarded_B'], r['peer_verified_B'],
               r['workspace_B']] == [b - 16, M - 1, M, b + 32], 'cancel and cleanup')
    for engine, data in [('nettle', software), ('host-aesni', afalg)]:
        [row] = [r for r in data if r['batch_B'] == b and r['message_B'] == M]
        [trace] = [r for r in traces if r['batch_B'] == b and r['provider'] == engine]
        check(row['entry'] == 'read' and row['workspace_wipe_B'] == b + 32, 'READ')
        check(row['gather_B'] == row['inplace_B'] == M, 'data movement')
        for operation, extra in [('cbc', 64), ('ecb', 16)]:
            check(row[operation + '_B'] == M + extra, operation)
            check(row['first_' + operation + '_B'] == b, 'first transfer')
            check(0 < row['last_' + operation + '_B'] <= b and
                  (row[operation] - 1)*b + row['last_' + operation + '_B'] == M + extra,
                  'full lots + last')
        submits = row['cbc'] + row['ecb'] if engine == 'host-aesni' else 0
        check(row['accept'] == row['send'] == row['recv'] == submits ==
              trace['accept4'] == trace['sendmsg'] == trace['recvfrom'], 'syscalls')
        check(row['setup'] == trace['socket'] + trace['bind'] + trace['setsockopt'],
              'key setup')
        check(row['close'] <= trace['process_close'], 'descriptor cleanup')
        pages = b // 4096 if submits else 0
        result.append(dict(
            batch_B=b, provider=engine, cbc=row['cbc'], ecb=row['ecb'],
            first_message_cbc_B=row['first_cbc_B']-64,
            first_message_ecb_B=row['first_ecb_B']-16,
            last_cbc_B=row['last_cbc_B'], last_ecb_B=row['last_ecb_B'],
            sends=trace['sendmsg'], receives=trace['recvfrom'],
            transport_calls=3*submits + row['setup'] + row['close'],
            socket_each_direction_B=(row['cbc_B'] + row['ecb_B']) if submits else 0,
            gather_B=row['gather_B'], inplace_B=row['inplace_B'],
            heap_B=row['workspace_wipe_B'], two_heaps_B=2*row['workspace_wipe_B'],
            est_tx_pages=pages, est_rx_min_pages=pages, est_rx_max_pages=pages+bool(pages)))
with (out / 'matrix.csv').open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=result[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(result)
