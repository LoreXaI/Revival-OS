#!/usr/bin/env python3
"""Read only sealed host clocks. No payload, retries, timing admission or fitting.

Run with one positional argument, the private lab-results directory.
Each case pins its manifest. Only the files used here are verified against it.
All intervals use the PC monotonic clock. An RPC envelope includes local work,
SSH and remote execution. Overlapping observers do not establish causality.
"""
import argparse
import csv
from hashlib import sha256
import io
import json
from pathlib import Path


# Family, case identifier, SHA-256 of the corresponding manifest.
CASES = (
    ('opt', 'raid1-opt-01-mixed96-04-smb',
     'eaec20ba10449c2421271cdc300869794841c0abdd42bc1a3b486f5e354dc28d'),
    ('opt', 'raid1-opt-01-mixed96-05-smb',
     'ec05aa07c26317971811f13f430781e55207cf964f526363ed09a27f549b5c30'),
    ('opt', 'raid1-opt-02-ref-mixed-01-smb',
     '6089d01cf15a26dfb1c3ce9cde52576d8fe5236d65a85001c321e7656228f6a9'),
    ('eth95', 'eth06-95-r4-05-smb-100',
     'f704f01ef4bff8be6cd4d990ea3550e55adb78b4b4c8d0d67e4a5a4540a0d2ad'),
    ('eth95', 'eth06-95-r5-06-smb-110',
     '3bf4fedcbe0c57965e2234149f01fed492560653c829ece085fb09db6f598350'),
    ('eth95', 'eth06-95-r7-07-smb-000',
     'd3932f4736fd84fc38733c49031a1a2b5866de0df240392e48122df1d6f60f32'),
    ('eth95', 'eth06-95-r7-08-smb-010',
     '5b83917d6c415229d63569df2ae964c2152f0f9ea362e8a2d8bf45752b203a6a'),
    ('eth95', 'eth06-95-r7-09-mixed-110',
     'f9d03d02f2b8978eda0b68a5f440b85722bbf8bc5aea3ab9f674f92c87df1b8e'),
    ('eth95', 'eth06-95-r8-09-mixed-110',
     'ac376595f9810844b5b2091dd23ae34cb1bcb572edb939050c4155e1c3d22b41'),
    ('f6-p4-app', 'eth06-f6-92-d-a8',
     'dfbb6e875f600e5545bda9f0a81633c3f6f5877dcff5d92760434ef3173da7f2'),
    ('f6-p4-app', 'eth06-f6-92-d-b1',
     '0f9dcfb131ca585a378f30d6651626295e6faae2a4bc9456e4dba95c6c018f7c'),
    ('f6-p4-app-combinations-r2', 'eth06-f6-92-extra-d-default-1-r2',
     '186a84026a1d8686b87155e94fff3db34fa6ae2c9a3155bb5d6e18f79c33cf07'),
    ('f6-p4-app-combinations-r2', 'eth06-f6-92-extra-d-default-8-r2',
     '27fc92464bf28d6158d0c74d615926b1a0fc1e05a56c6954791f0c25c230b8dd'),
    ('f6-p4-app-combinations-r2', 'eth06-f6-92-extra-first128-8-r2',
     'adb468f184849b9bd968224d8c36f8a570d0511012b88e37012deae6ac2b1ac7'),
    ('f6-p4-app-combinations-r2', 'eth06-f6-92-extra-iov120-1-r2',
     'a943e88bb6a367de91ce93f01e347ee15a6b045c53172f28d56702101e616f3b'),
    ('f6-p4-app-combinations-r2', 'eth06-f6-92-extra-iov132-1-r2',
     '675fff9573617e5ea82e3df005db50f46a3d86e656e2730c54cafb993bb82026'),
    ('f6-p4-app-r2', 'eth06-f6-92-d-b1-r2',
     'e6e5f9bfe906efb65beae1877fcdac1620e824bd562ec158eb682d46fb7056f2'),
    ('f6-p4-app-r3', 'eth06-f6-92-d-a2',
     'a57801074cf2d0a7796fe111581a0b3f097eee78a8bab0b13c90cc74f40c9629'),
    ('f6-p4-app-r3', 'eth06-f6-92-d-b1-r3',
     '0638af6134de17290671b52caec57356c9d81ffd6270d933e50657c0a316e5cf'),
    ('f6-p4-app-r3', 'eth06-f6-92-d-b2',
     'c7ae37d74d93a36f2bd904e42b6a23be1bf9661a161395a936fad9e2ede050f6'),
    ('f6-p4-peer-diagnostic', 'eth06-f6-92-p4-igb-01-off-after',
     '28c2cf47dc6f3a4fd71ca88c33a104bafdc371105022f4018600fdac342ee69a'),
    ('f6-p4-peer-diagnostic', 'eth06-f6-92-p4-igb-01-off-before',
     'c895a5f57cc656b5641e331f1ef1a72c27accbbdbda7a023ccb2ba1412339906'),
    ('f6-p4-peer-diagnostic', 'eth06-f6-92-p4-igb-01-on',
     '69323b5fb10868603d50bb043c8031c86844b8831d047f7ff8aa26da3b3c4bb0'),
)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def paths(lab, family, name):
    if family == 'opt':
        folder = lab / name[:12] / 'b' / name.removesuffix('-smb') / name
        return folder, folder
    if family == 'eth95':
        _, _, revision, label = name.split('-', 3)
        base = (lab / 'eth-06/b' / f'f6-95-live-{revision}' /
                f'eth06-91-r4-supplement-95-{revision}' / label)
        return base, base / 'smb' / name
    folder = lab / 'eth-06/b' / family / name
    return folder, folder


def union_ns(spans):
    """Measure union, counting simultaneous observers only once."""
    elapsed, stop = 0, 0
    for a, b in sorted(spans):
        require(0 <= a <= b, 'overlap clock')
        elapsed += max(0, b - max(a, stop))
        stop = max(stop, b)
    return elapsed


def envelope(events, start, stop):
    require(start < stop, 'control order')
    hits, spans = {}, []
    for role, samples in events.items():
        subset = [(max(a, start), min(b, stop)) for a, b in samples if a < stop and b > start]
        spans.extend(subset)
        hits[role] = len(subset)
    return dict(duration_ns=stop-start, observer_rpcs=hits, observer_union_ns=union_ns(spans))


def endpoint_deltas(pair, start, end):
    rows = pair['rows']
    require(end and [x['nas']['marker'] for x in rows] == ['first', 'last'], 'TCP pair')
    result = {}
    for side in ('nas', 'pc'):
        a, b = [row[side] for row in rows]
        lo, hi = a['system'], b['system']
        require(lo['send_ns'] <= lo['reply_ns'] < start < end <
                hi['send_ns'] <= hi['reply_ns'], 'wider TCP window')
        x, y = a['tcp'], b['tcp']
        require(all(x[k] == y[k] for k in ('cookie', 'inode', 'local_port', 'peer_port')),
                'same socket')
        fields = ('total_retrans', 'bytes_retrans', 'dsack_dups', 'total_rto')
        counters = {k:[x[k], y[k]] for k in fields}
        require(all(0 <= before <= after for before, after in counters.values()), 'TCP counters')
        result[side] = dict(counters=counters, span_ns=[hi['send_ns']-lo['reply_ns'],
                                                       hi['reply_ns']-lo['send_ns']])
    return result


def session(lab, family, name, pin):
    base, child = paths(lab, family, name)
    manifest = (base / 'manifest.json').read_bytes()
    require(sha256(manifest).hexdigest() == pin, 'manifest')
    entries = json.loads(manifest)

    def raw(file):
        path = child / file
        data = path.read_bytes()
        require(sha256(data).hexdigest() == entries[str(path.relative_to(base))], 'source')
        return data

    def load(stem):
        return json.loads(raw(stem + '.json'))

    clocks = load('guard-clocks')
    require(clocks['clock'] == 'host-monotonic-ns', 'PC clock')
    first = min(x['first_ns'] for x in clocks['roles'].values())
    transport = load('transport')
    events = {}
    for role in ('irq', 'health'):
        samples = transport['events'][role]['samples']
        times = [(x['host_send_ns'], x['host_reply_ns']) for x in samples]
        require(times and all(first <= a <= b for a,b in times)
                and all(b <= c for (_,b),(c,_) in zip(times,times[1:])), 'observer order')
        events[role] = times

    def present(file):
        return str((child / file).relative_to(base)) in entries

    csv_name = 'get.csv' if present('get.csv') else 'get-prefix.csv'
    rows = list(csv.DictReader(io.StringIO(raw(csv_name).decode('ascii'))))
    require(not rows or rows[0]['event'] == 'begin', 'missing start')
    start = int(rows[0]['start_ns']) if rows else None
    end = int(rows[-1]['end_ns']) if rows and rows[-1]['event'] == 'end' else None
    last = transport['end_ns']
    if end is not None:
        require(start < end and (last is None or end <= last), 'GET clock')
    censuses = load('edge-rpc')
    require([x['side'] for x in censuses] == ['before', 'after'][:len(censuses)], 'census order')
    checks = {}
    for rpc, proof in zip(censuses, load('census'), strict=True):
        side = rpc['side']
        a, b = rpc['begin_ns'], rpc['pc_ns']
        require(proof['side'] == side and proof['pc_ns'] == b, 'census mismatch')
        if side == 'before':
            require(first <= a and (start is None or b <= start), 'pre timing')
        else:
            require(end is not None and end <= a and (last is None or b <= last), 'post timing')
        checks[side] = dict(**envelope(events, a, b), command_bytes=rpc['command_bytes'])
        active = f'client-{side}-active96'
        if present(active + '.json'):
            x = load(active)
            a2, b2 = x['begin_ns'], x['end_ns']
            edge = start if side == 'before' else last
            require(b <= a2 and (edge is None or b2 <= edge), 'MD control order')
            checks[side]['active96'] = dict(**envelope(events, a2, b2),
                after_census_ns=a2-b, until_next_edge_ns=edge-b2 if edge else None)

        if side == 'after':
            checks[side]['from_get_end_to_census_ns'] = a-end
        elif start:
            checks[side]['from_census_to_get_ns'] = start-b
    state = load('window-result' if family == 'eth95' else 'result')
    extra = {}
    if name == 'raid1-opt-01-mixed96-05-smb':
        extra['wider_tcp'] = endpoint_deltas(load('endpoint-pair'), start, end)
        post = checks['after']
        active = post['active96']
        require(last-end == post['from_get_end_to_census_ns'] + post['duration_ns'] +
                active['after_census_ns'] + active['duration_ns'] + active['until_next_edge_ns'],
                'post chronology')
    return dict(id=name, manifest_sha256=pin, status=state['status'],
                observers={k:dict(n=len(v), max_rpc_ns=max(b-a for a,b in v)) for k,v in events.items()},
                get_from_first_ns=start-first if start else None,
                end_from_first_ns=end-first if end else None,
                transport_status=transport['status'],
                transport_from_first_ns=last-first if last else None,
                after_get_to_transport_ns=last-end if end and last else None,
                checks=checks, **extra)


def reduce(lab):
    records = [session(lab, *case) for case in CASES]
    historical = [r for r in records if r['id'].startswith('eth06-')]
    calls = [(d['duration_ns'], r['id'], side) for r in historical
             for side,d in r['checks'].items()]
    peak, name, side = max(calls)
    return dict(use='diagnostic only, observer overlap is not causation',
                clock='PC monotonic, durations in ns',
                historical=dict(scope='ETH-06 P4 applications and 91 R4 supplement 95 only',
                    windows=len(historical), complete_censuses=len(calls),
                    limit='No origin assigned to the 3401 ms clue beyond these records',
                    max_census_ns=peak, window=name, side=side,
                    rounding_to_3401_ms=sum(3400500000 <= dt < 3401500000 for dt,_,_ in calls)),
                windows=records)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lab', type=Path)
    print(json.dumps(reduce(parser.parse_args().lab), indent=2, sort_keys=True))
