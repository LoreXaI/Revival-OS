# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the sealed ETH-06 T0 archives once. No connection or validation replay.

python3 -B -m eth06.f6_raw85 "$B/vendor85" > "$OUT/ack-counters.json"
"""
import json
from pathlib import Path
import sys

from .f5_84.freeze import pack
from .t0_85.reduce85 import SEAL, load, read, require

ACK = ('DelayedACKLost', 'TCPDSACKOldSent', 'TCPDSACKOfoSent',
       'DelayedACKs', 'DelayedACKLocked')
GLOBAL = ('RetransSegs', 'TCPLossProbes', 'TCPFastRetrans', 'TCPTimeouts',
          'TCPDSACKRecv', 'TCPSpuriousRTOs', 'TCPSpuriousRtxHostQueues')
SOCKET = ('total_retrans', 'bytes_retrans', 'total_rto', 'dsack_dups',
          'segs_in', 'segs_out', 'data_segs_out', 'data_segs_in', 'rcv_ooopack')
EDGES = ('before', 'after')


def counters(raw):
    lines = [line.split()[1:] for line in raw.decode('ascii').splitlines()
             if line.startswith('TcpExt: ')]
    require(len(lines) == 2, 'TcpExt header and values')
    names, values = lines
    require(len(names) == len(set(names)) == len(values), 'ambiguous TcpExt header')
    data = dict(zip(names, values))
    require(all(data.get(k, '').isdigit() for k in ACK), 'missing ACK counter')
    return {k: int(data[k]) for k in ACK}


def delta(a, b):
    require(a.keys() == b.keys() and all(type(a[k]) is int and type(b[k]) is int
            and 0 <= a[k] <= b[k] for k in a), 'missing, reset or wrapped counter')
    return {k: b[k] - a[k] for k in a}


def endpoint(pair, role):
    detail = pair['details'][role]
    a, b = [detail[e]['tcp'] for e in EDGES]
    require(detail['verified'] and a['cookie'] == b['cookie'] and a['inode'] == b['inode']
            and a['sample_ns'] < b['sample_ns'], 'socket continuity')
    diff = delta(*[{k: row[k] for k in SOCKET} for row in (a, b)])
    require(all(pair['result'][role]['tcp'][k] == v for k, v in diff.items()),
            'socket delta')
    # Both pinning and deduplication apply to the selected host counters only.
    bounds = [{k: detail[e]['global'][k] for k in GLOBAL} for e in EDGES]
    return (dict(delta=diff, rtt_us=[a['rtt'], b['rtt']],
                 rttvar_us=[a['rttvar'], b['rttvar']], rto_us=[a['rto'], b['rto']]),
            bounds)


def window(root, w, origin):
    alias, pins, recorded = origin
    require(alias == w['alias'] and recorded['status'] == w['source_status']
            and w['owner_return'] and w['safety_postflight'], 'window identity')
    direction, shape = w['case'].split('-')
    n = 1 if shape == 'single' else 2
    hosts = ('pc', 'nas') if direction == 'rx' else ('nas', 'pc')
    out = {k: w[k] for k in ('index', 'case', 'phase', 'status', 'manifest_sha256')}
    if w['status'] == 'excluded':
        out['reason'] = w['reason']
    name = w['id']

    def source(key):
        return read(root / alias / key, pins[key])

    edges = {}
    for edge in EDGES:
        prefix = name + '/' + edge
        ip = prefix + '.ipv4-namespace.raw'
        if ip in pins:
            scope = json.loads(source(prefix + '.ipv4-scope.json'))
            blob = source(ip)
            require(direction == 'rx' and scope['presence'] and scope['namespace'] == 'init_net'
                    and not scope['exclusive_attribution']
                    and source(prefix + '.raw').endswith(b'F5_OPTIONAL_IP_EDGE\n' + blob),
                    'NAS namespace boundary')
            edges[edge] = dict(sha256=pins[ip], values=counters(blob))
    out['nas_tcp_ext'] = dict(edges=edges, delta=None)
    if len(edges) == 2:
        out['nas_tcp_ext']['delta'] = delta(*(edges[e]['values'] for e in EDGES))
    out['flows'] = []
    host_only = {}
    for i in range(1, n + 1):
        flow = f'{name}-{i:02}'
        key = f'{name}/{flow}/pair.json'
        pair = json.loads(source(key))
        spec = pair['spec']
        require(spec['id'] == flow and spec['direction'] == direction.upper()
                and spec['MiB'] * n == 32 and spec['rate_MiB_s'] * n == 4
                and (spec['source'], spec['target']) == (('ryzen', 'ge0') if direction == 'rx'
                                                          else ('ge0', 'ryzen')), 'flow')
        record = dict(pair_sha256=pins[key])
        out['flows'].append(record)
        if w['index'] == 8:
            require(pair['status'] == 'interrupted' and not pair['details']
                    and 'result' not in pair, 'unexpected endpoint results')
            continue
        require(pair['status'] == 'complete', 'incomplete pair')
        for role, host in zip(('tx', 'rx'), hosts):
            record[host], bounds = endpoint(pair, role)
            require(host_only.setdefault(host, bounds) == bounds, 'shared counters disagree')
    out['sender'] = hosts[0]
    out['global_delta'] = {host: delta(*bounds) for host, bounds in host_only.items()}
    return out


def derive(root):
    close, origins, _ = load(root)
    rows = [window(root, w, origins[w['id']]) for w in close['windows']]
    require([r['index'] for r in rows] == list(range(1, 18)) and
            [r['index'] for r in rows if r['status'] != 'complete'] == [4, 8, 15]
            and [r['index'] for r in rows if r['nas_tcp_ext']['delta'] is not None]
            == [5, 6, 7, 9, 10, 11, 12, 13], 'coverage')
    return dict(schema='eth06-t0-85-ack-counters-v1', source_sha256=SEAL,
                fit_allowed=False, selection_allowed=False, windows=rows,
                scope=[
                    'Existing validation, diagnostic only. Slots 4, 8 and 15 stay excluded.',
                    'Direction relative to NAS. Socket deltas per flow. RTT, RTT variation and RTO in us at both edges only.',
                    'Selected global TCP deltas once per host per window after identical boundary values across sockets.',
                    'Outer NAS init_net TcpExt includes SSH and guards. Missing on TX, before only on slot 8. No flow attribution.',
                    'No PC packet capture, ACK option bytes or timer arm/expiry in these six manifests. RTO is not PTO.'])


if __name__ == '__main__':
    sys.stdout.buffer.write(pack(derive(Path(sys.argv[1]))))
