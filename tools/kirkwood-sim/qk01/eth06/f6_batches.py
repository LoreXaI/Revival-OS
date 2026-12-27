# SPDX-License-Identifier: GPL-3.0-or-later
"""Join actual Linux client lengths to the S1 fixture, never to guest timing as a fit."""
import csv
import json
from pathlib import Path
import sys
from statistics import median

from . import f6_smb_guest
from .f5_84 import services
from .f5_84.freeze import pack
from .f6_cross import gather
from .f6_service import ROOT
from .sustained import MIB, require
from .t0_85.evidence import read

PINS = {
    'arm': '7acfea60f463e8617b457585def77825398e85dc518b1b726f47c42ff95ef9d4',
    'host': '4b4bd0721807063330700dcb340a501bf659550ac7bdc3001c3ef1b0818a03de'
}
OPS = ('setup', 'accept', 'send', 'recv', 'close')
SUM = ('gather_B', 'inplace_B', 'workspace_wipe_B', 'cbc', 'ecb', 'cbc_B', 'ecb_B') + OPS
BATCH = 120 * 1024
SRAM = 2048 - 128


def fixture(folder, mode):
    table = {}
    raw = read(folder / ('s1-' + mode + '.csv'), PINS[mode])
    for row in csv.DictReader(raw.decode('ascii').splitlines()):
        require(row.pop('entry') == 'read', 'entry')
        r = {k:int(v) for k,v in row.items()}
        n = r['message_B'] - 80
        require(n not in table and r['batch_B'] == BATCH and r['gather_B'] == BATCH-64, 'layout')
        for k, extra in [('cbc',144), ('ecb',96)]:
            last = r['last_'+k+'_B']
            require(0 < last <= BATCH and (r[k]-1)*BATCH + last == r[k+'_B'] == n+extra,
                    'phase length')
        table[n] = r
    return table


def cost_control():
    """Standalone historical control. The whole service time is not a per-lot price."""
    path = ROOT.parent/'qk01/bus-v1/pairs.json'
    pin = '714a4b72d790a1ca55a15b4e4f4e67376d59344abbeb9fd5655245b2b0645388'
    data = json.loads(read(path, pin))
    require(data['schema'] == 'bus-pairs-v1' and data['source_kind'] == 'physical'
            and not data['fit_allowed'], 'BUS-01 control')
    control = {}
    for key, group, size in [('controls','tx-',0), ('concurrent','short-',32),
                             ('concurrent','overlap-',512)]:
        runs = [(t, r) for t in data[key] if t['id'].startswith(group)
                for r in t['runs'] if r['work'] == 'tx-marvell']
        require(len(runs) == 3 and all(t['verified'] and r['useful_B'] == 8*MIB+80
                and r['cpu_scope'] == 'thread' and t['global_irq_delta']['37'] == 138
                and (key == 'controls' or any(a['work'] in ('copy','copy-32') and a['useful_B'] == size*MIB
                     and a['start_ns'] < r['end_ns'] and a['end_ns'] > r['start_ns']
                     for a in t['runs'])) for t,r in runs), 'CESA cohort')
        control[str(size)+'_MiB_copy'] = dict(ids=[t['id'] for t,_ in runs],
                            median_duration_ns=median(r['end_ns']-r['start_ns'] for _,r in runs),
                            median_cpu_ns=median(r['cpu_ns'] for _,r in runs),
                            median_cpu_ns_B=median(r['cpu_ns']/r['useful_B'] for _,r in runs))
    return dict(sha256=pin, origin='BUS-01 H3, standalone TX, 8 MiB + 80 B, 120 KiB batches',
                use='No per-lot pricing, no inference for smaller messages or S1 Direct CPU.',
                global_irq37_each=138, by_load=control)


def join(folder):
    arm, host = (fixture(folder, mode) for mode in ('arm','host'))
    require(arm.keys() == host.keys(), 'provider shapes')
    for n,r in arm.items():
        require(all(r[k] == host[n][k] for k in r if k not in OPS), 'provider drift')
    report = f6_smb_guest.run(folder/'smb.json')
    require(report == json.loads((folder/'smb-report.json').read_bytes()), 'client replay')
    guest = json.loads((folder/'smb.json').read_bytes())
    totals = {}
    for case in guest['results']:
        cap = case['max_read_B']
        rows = [host[n] for n in case['submit_lengths_B']]
        shape = services.geometry(49*MIB, cap)
        cost = {k:sum(r[k] for r in rows) for k in SUM}
        require(all(cost[k] == shape[k] for k in ('cbc','ecb')) and
                cost['gather_B'] == gather(cap,49*MIB)['direct_gather_B'] and
                cost['send'] == cost['recv'] == cost['cbc']+cost['ecb'] and
                cost['accept'] == 2*len(rows), 'S1 mismatch')
        # Conditional on a 2 KiB SRAM, 128 B descriptor area, no further
        # splitting by AF_ALG or scatterlists. Never a count of IRQs.
        slices = sum((r[k]-1)*(BATCH//SRAM) + (r['last_'+k+'_B']+SRAM-1)//SRAM
                     for r in rows for k in ('cbc','ecb'))
        charge = [(n+65535)//65536 for n in case['submit_lengths_B']]
        cost.update(cesa_slices_if_unsplit=slices, read_count=len(rows), cap_B=cap,
                    full_credits_if_multicredit=charge[0], total_credit_units=sum(charge),
                    full_last_B=[rows[0]['last_cbc_B'], rows[0]['last_ecb_B']])
        require(totals.setdefault(cap,cost) == cost, 'buffer changes work')
    return dict(schema='eth06-f6-s1-batches-v1', fit_allowed=False, promotion=False,
                control=cost_control(), s1_sha256=PINS, client_extract_sha256=report['extract_sha256'],
                scope='49 MiB. Guest sizes, S1 per-message fixture summed, host AF_ALG calls. '
                      'Credits and CESA slices conditional. No CPU cost or hardware timing.',
                totals=[totals[k] for k in sorted(totals)])


if __name__ == '__main__':
    sys.stdout.buffer.write(pack(join(Path(sys.argv[1]))))
