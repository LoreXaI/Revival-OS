# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline replay of the ETH-06 83 Linux, guest and GE1 pilot observations."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from . import MIB, NS, require
from .. import ack83


def sizes(trials, expected=(8, 4, 1, 1, 4, 8)):
    require([t['max_read_MiB'] for t in trials] == list(expected), 'order')
    require(len({t['digest'] for t in trials}) == 1, 'content')
    for test in trials:
        stride = test['max_read_MiB'] * MIB
        rows = test['rows']
        gaps = []
        total = 0
        for offset, length, gap, reply, write in rows:
            require(offset == total and length == min(stride, 49*MIB-total) > 0, 'offset')
            require(reply > 0 and write > 0 and gap >= reply+write, 'times')
            gaps.append(gap)
            total += length
        require(total == 49*MIB and sum(gaps) <= test['duration_ns'], 'coverage')
        require(median(r[2] for r in rows if r[1] == stride) == test['median_full_ns']
                and max(gaps) == test['maximum_ns']
                and sum(g >= NS//2 for g in gaps) == test['ge_500ms'], 'distribution')


def dual(boots):
    require([(b['smb'], b['nfs']) for b in boots] == [(0, 1), (1, 0)], 'roles')
    for boot in boots:
        runs = boot['runs']
        require([(x['mode'], x['case']) for x in runs] ==
                [(m, c) for m in ['free', 'limited'] for c in ['nfs', 'smb', 'mixed']], 'cases')
        for r in runs:
            smb, nfs = [r['nic'][boot[k]] for k in ('smb', 'nfs')]
            require((smb['tx_B'] >= 32*MIB) == (r['case'] != 'nfs'), 'SMB path')
            require((min(nfs['tx_B'], nfs['rx_B']) >= 32*MIB) == (r['case'] != 'smb'), 'NFS path')
            if r['case'] == 'mixed':
                overlap = r['client_overlap_ns']
                require(0 < overlap <= min(r['smb_ns'], r['nfs_read_ns']) and
                        r['overlap_lower_bound_after_first_smb_MiB_ns'] ==
                        max(0, overlap-r['smb_first_MiB_ns']), 'overlap')


def flow(row):
    size = row['size_B']
    tx, rx = row['tx']['tcp'], row['rx']['tcp']
    require(size == tx['bytes_acked'] == rx['bytes_received'] ==
            tx['bytes_sent']-tx['bytes_retrans'] > 0, 'bytes')
    require(0 <= tx['total_retrans'] < tx['data_segs_out'], 'segments')
    return tx['data_segs_out']-tx['total_retrans']


def matrix(trial, directions, rate):
    require(trial['origin'] == 'physical' and not trial['fit_allowed'] and not trial['reserve']
            and trial['md_no_io'] and trial['returned']['status'] == 'pass'
            and all(trial['returned'][k] for k in ('tcp_cleanup', 'ge0_equivalent',
                    'ge1_address_absent', 'proxy_dir_removed')), 'return')
    require([g['direction'] for g in trial['groups']] == directions, 'matrix')
    for nic in trial['nic_deltas'].values():
        require(len(nic) == 8 and not any(nic[i] for i in (2, 3, 6, 7)), 'interface')
    for group in trial['groups']:
        rows = group['series']
        require([r['port'] for r in rows] == ['ge0', 'ge1'] and
                '-'.join(r['role'] for r in rows) == group['direction'], 'layout')
        spans = [r['span_ns'] for r in rows]
        overlap = min(y for _, y in spans) - max(x for x, _ in spans)
        require(overlap == group['overlap_ns'] and
                all(100*overlap >= 95*(y-x) > 0 for x, y in spans), 'overlap')
        for r, client in zip(rows, ['pc', 'i3']):
            endpoints = [r['port'], client] if r['role'] == 'tx' else [client, r['port']]
            require([r['sender'], r['receiver']] == endpoints, 'path')
            require(r['offer_MiB_s'] == rate and r['size_B'] == 16*MIB, 'offer')
            flow(r)


def concurrent(record, reference):
    entries = record['results']
    require(record['client_buffer_B'] == 0 and len(entries) == len(reference) == 6, 'default')
    results = []
    for case, one in zip(entries, reference):
        cap = case['max_read_MiB']
        rows = case['rows']
        require(cap == one['max_read_MiB'] and case['digest'] == one['digest']
                and len(rows) == len(one['rows']), 'object')
        last = 0
        gaps = []
        depth = 0
        previous = 0
        for submit, recv, sink in rows:
            require(previous < submit <= recv <= sink <= case['duration_ns'] and sink > last,
                    'client order')
            depth = max(depth, sum(start <= submit < end for start, end, _ in rows))
            gaps.append(sink-last)
            previous, last = submit, sink
        require(depth == 16//cap, 'window')
        results.append((depth, sum(x >= NS//2 for x in gaps), max(gaps)))
    return results


def equal_offer(singles, reserve, followup):
    require(singles['origin'] == 'physical' and not singles['reserve'] and not singles['fit_allowed']
            and singles['md_no_io'] and singles['returned']['status'] == 'pass'
            and all(singles['returned'][k] for k in ('tcp_cleanup', 'ge0_equivalent',
                    'ge1_address_absent', 'proxy_dir_removed')), 'release')
    rows = singles['series']
    order = [(r['port'], r['role']) for r in rows]
    require(order == [('ge0', 'tx'), ('ge1', 'tx'), ('ge1', 'rx'), ('ge0', 'rx')], 'order')
    end = 0
    for row in rows:
        a, b = row['span_ns']
        require(end <= a < b and row['size_B'] == 32*MIB and row['offer_MiB_s'] == 4, 'single')
        end = b
        flow(row)
    for role, dual_pair in [('tx', reserve), ('rx', followup['groups'][0])]:
        samples = {r['port']: [r] for r in rows if r['role'] == role}
        samples['dual'] = dual_pair['series']
        for name, flows in samples.items():
            n = sum(r['size_B'] for r in flows)
            retrans = sum(r['tx']['tcp']['total_retrans'] for r in flows)
            cpu = sum(r[role]['cpu_ns'] for r in flows)
            require(n == 32*MIB and sum(r['offer_MiB_s'] for r in flows) == 4 and
                    all(r['sender' if role == 'tx' else 'receiver'] in ('ge0', 'ge1')
                        for r in flows), 'dose')
            require(singles['equal_offer'][role][name] ==
                    dict(bytes=n, connections=len(flows), nas_endpoint_cpu_ms_per_MiB=cpu/32000000,
                         retrans=retrans, retrans_per_MiB=retrans/32), 'equal offer')


def review(folder):
    from .compare83 import compare
    def load(name):
        return json.loads((folder/(name+'.json')).read_bytes())
    items = load('manifest')['attachments']
    for name, digest in load('manifest')['sources']['code_sha256'].items():
        script = Path(__file__).resolve().parents[1] / name
        require(script.resolve().is_relative_to(Path(__file__).resolve().parents[1])
                and sha256(script.read_bytes()).hexdigest() == digest, 'code')
    require(set(items) == {p.name for p in folder.glob('*.json')} - {'manifest.json'}, 'inventory')
    for name, sig in items.items():
        require(Path(name).name == name and sha256((folder/name).read_bytes()).hexdigest() == sig, 'hash')
    require(ack83.summarize(folder.parent) == load('ack'), 'historical reduction')
    sizes(load('limits')['results'])
    concurrent(load('qd83'), load('limits')['results'])
    signing = load('sign')
    sizes(signing['results'], (8, 8, 8, 8))
    require(signing['release'] and [e['method'] for e in signing['service']] ==
            ['encrypt', 'sign', 'sign', 'encrypt'] and
            all(e['tx_bytes'] > 49*MIB for e in signing['service']), 'profiles')
    control = load('check')
    sizes(control['results'], (8, 8, 8))
    idle = ['idle', 'none', '0', '0']
    before, during, after = control['edges']
    require(control['release'] and control['speed_cap_KiB_s'] == 32768 and
            all(r['before'] == r['after'] == idle for r in (before, after)), 'idle')
    left, right = during['before'], during['after']
    require(left[0] == right[0] == 'check' and left[2:] == right[2:] == ['0', '0'], 'md')
    initial, limit = map(int, left[1].split(' / '))
    last, total = map(int, right[1].split(' / '))
    require(0 < initial < last < limit == total, 'progress')
    dual(load('dual'))
    parts = load('decode')
    require(len(parts) == 4 and len({p['decoded_sha256'] for p in parts}) == 1, 'frames')
    for p in parts:
        require(p['requests'][-1][-1] == 9963103 and len(p['requests']) == 39, 'ranges')
        require([s['frames'] for s in p['streams']] == [1125, 1938], 'streams')
    web = load('protocol')['records']
    require([r['status'] for r in web[:4]] == [200, 200, 200, 403] and not web[3]['created'], 'TLS')
    require([r['method'] for r in web[4:]] == ['PUT','GET']*2 and
            len({r['sha256'] for r in web[4:]}) == 1, 'SFTP')
    rt = load('rtorrent')
    require(rt['payload_bytes'] == rt['pieces']*32768 == 8*MIB, 'pieces')
    for phase in ('transfer', 'recheck'):
        row = rt[phase]
        require(row['busy_ticks'] == sum(row['proc_stat_ticks'][i] for i in (0,1,2,5,6)), 'ticks')
    amule = load('amule')
    require(amule['highid_both'] and amule['sha256_verified'] and amule['same_inode']
            and amule['inputs']['fixture']['bytes'] == 12*MIB, 'aMule')
    for peer in amule['endpoints'].values():
        row = peer['full']
        require(row['application_ticks'] == sum(row['delta'][k] for k in
                ('core_user', 'core_system', 'api_user', 'api_system')) and
                row['application_ms_per_MiB'] == row['application_ticks']*10/12, 'aMule CPU')
    require(compare(load('dual-h3'), (folder/'forecast.json').read_bytes()) == load('score'), 'reserve')
    matrix(load('matrix-83i'), ['rx-rx', 'tx-rx', 'rx-tx'], 2)
    matrix(load('matrix-83j'), ['tx-tx', 'rx-rx', 'tx-rx', 'rx-tx'], 4)
    equal_offer(load('singles'), load('dual-h3'), load('matrix-83i'))
    simultaneous = [*load('dual-h3')['series']]
    for name in ('matrix-83i', 'matrix-83j'):
        for group in load(name)['groups']:
            simultaneous.extend(group['series'])
    require(len(simultaneous) == 16, 'pairs')
    retries = 0
    for row in simultaneous:
        tx = row['tx']['tcp']
        repeats = tx['total_retrans']
        require(tx['total_rto'] == 0 and tx['dsack_dups'] == repeats
                and tx['bytes_retrans'] == 376*repeats and flow(row) == 11776, 'TCP totals')
        if row['sender'] in ('ge0', 'ge1'):
            require(repeats == 0, 'TX')
        retries += repeats
    require(retries == 27, 'retries')
    pilot = load('pilot')
    require(not pilot['reserve'] and pilot['returned']['tcp_cleanup'] and pilot['md_no_io'], 'pilot')
    all_flows = simultaneous + load('singles')['series'] + pilot['series']
    require(len({r['id'] for r in all_flows}) == 22 and
            sum(r['size_B'] for r in all_flows) == 416*MIB, 'total')
    require([flow(r) for r in pilot['series']] == [11776, 11776], 'pilot geometry')


if __name__ == '__main__':
    review(Path(sys.argv[1]))
    print('ETH-06 turn83-v1 OK')
