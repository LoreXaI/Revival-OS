# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild F3 sustained evidence locally. No network, clock joins or fitting."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import EDGES, MIB, NS, measure, require
from .scenarios import controls
from ..observer.cumulative import socket_worker as sw

PHASES = ('single', 'alone', 'rename', 'hash', 'copy')
LENGTH = 2**32 + MIB


def historic(root):
    path = root/'socket-five-v1/observations.json'
    require(sha256(path.read_bytes()).hexdigest() ==
            '47ff801ef72a685260e6ab4aa5fce40ac3a74be9f317f4f38eb70cde1f965d37', 'history')
    rows = json.loads(path.read_bytes())
    order = sw.verify_design(root/'socket-cost-v1/comparison-design.json')
    sw.reduce_supplement(rows, order, root/'socket-stop-v1/supplement.json')
    gets = sum(len(r['spans']) for r in rows)
    return dict(origin='physical_supplement', sessions=len(rows), gets=gets,
                bytes_per_get=sw.deferred.SIZE, total_B=gets*sw.deferred.SIZE,
                within_get_progress=None, new_physical_observations=0)


def marker(index):
    buf = bytearray(str(index+1).encode()*131072)
    buf[65536:65542] = f'EDGE-{index}'.encode()
    return buf


def pattern_digest():
    h = sha256()
    pos = 0
    zero = bytes(MIB)
    for i, edge in enumerate(EDGES):
        while pos < edge-65536:
            part = zero[:edge-65536-pos]
            h.update(part)
            pos += len(part)
        h.update(marker(i))
        pos += 131072
    h.update(bytes(LENGTH-pos))
    return h.hexdigest()


def bank_control(bank):
    """Toy interval on the existing ETH-T0 host fixture's synthetic clock."""
    require(bank['schema'] == 't0-h3-v4' and bank['source'] == 'ring_source'
            and bank['saved'] == len(bank['polls']) == 10 and not bank['lost'], 'mock only')
    start, end = 1283, 1293
    possible = certain = 0
    for poll in bank['polls']:
        a, b = poll['entry_ns'], poll['body_return_ns']
        # Synthetic offset uncertainty [-1,+1] ns. Half-open intervals.
        possible += a-1 < end and b+1 > start
        certain += a+1 < end and b-1 > start
    return dict(origin='ring_source', synthetic_interval_ns=[start, end], error_ns=1,
                possible_including_certain=possible, certain=certain,
                unobserved=bank['seen']-bank['saved'], attribution=None)


def decode(path):
    """Lossless relative encoding of serial pipe reads, one file, five blocks."""
    traces = {key: [] for key in PHASES}
    with path.open() as src:
        require(next(src) == 'phase\tgap_ns\tread_ns\tbytes\n', 'header')
        for line in src:
            name, gap, latency, amount = line.rstrip().split('\t')
            require(name in traces, 'phase')
            rows = traces[name]
            prev, total = rows[-1][1:] if rows else (0, 0)
            done = prev+int(gap)
            rows.append([done-int(latency), done, total+int(amount)])
    return traces


def guest(receipt, traces):
    require(receipt['root_unchanged'] is True and receipt['transport'] == 'SMB-encrypt',
            'fixture receipt')
    require([r['edge'] for r in receipt['boundaries']] == list(EDGES), 'missing edge')
    for i, row in enumerate(receipt['boundaries']):
        require(row['first'] == EDGES[i]-65536 and row['end'] == EDGES[i]+65536
                and row['sha256'] == sha256(marker(i)).hexdigest(), 'edge data')
    big = pattern_digest()
    small = sha256(bytes(64*MIB)).hexdigest()
    require(set(receipt['runs']) == set(traces) == set(PHASES) and
            all(traces.values()), 'missing trace')
    require(traces['alone'][-1][1] > 0, 'reference duration')
    reference = 64*MIB*NS//traces['alone'][-1][1]
    result = {}
    for key in PHASES:
        info = receipt['runs'][key]
        rows = traces[key]
        size = LENGTH if key == 'single' else 64*MIB
        require(info['sha256'] == (big if key == 'single' else small)
                and info['rows'] == len(rows) and rows[-1][2] == size == info['total']
                and rows[-1][1] == info['last_ns']
                and sha256(json.dumps(rows).encode()).hexdigest() == info['trace_sha256'],
                'capture identity')
        marks = info['marks']
        phase = None
        if key not in ('single', 'alone'):
            require(0 < marks['dispatch'] < marks['started'] < marks['done'] < rows[-1][1],
                    'incomplete guest action')
            phase = [marks['dispatch'], marks['done']]
        result[key] = measure(rows, size, phase=phase, reference_Bps=reference if phase else None)
    return result


def replay(folder):
    receipt = json.loads((folder/'guest.json').read_bytes())
    bank = json.loads((folder/'t0.json').read_bytes())
    return dict(schema='eth06-sustained-v1', fit_allowed=False, physical_verdict=None,
                historic=historic(folder.parent), qemu_arm926=guest(receipt, decode(folder/'reads.tsv')),
                eth_t0=bank_control(bank), synthetic=controls())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    computed = replay(folder)
    require(computed == json.loads((folder/'results.json').read_bytes()), 'results mismatch')
    print('PASS sustained-v1: historical sessions, guest receipts, T0 fixture and controls')
