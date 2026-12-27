# SPDX-License-Identifier: GPL-3.0-or-later
"""One core, distinct work units. Replay historical observations without a fit."""
import json
from pathlib import Path

from mem02.ethernet.audit import layout
from mem03.socket.utility import BATCH, GET

from . import gro
from .f6_service import CAPS
from .f5_84 import core, ethernet, services
from .sustained import MIB, require, review84
from .t0_85.evidence import read

ROOT = Path(__file__).resolve().parents[4] / 'wiki/docs/testing/evidence'
PLATEAU = 'eth06/turn84-v1/plateau-84a.json'
SOFTNET = 'eth06/gro-v1/h3.json'
MIXED = 'eth06/mixed84-v1/mixed.json'
HOST = 'mem03-close/v1/host.json'
PINS = {
    PLATEAU: '8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065',
    SOFTNET: ethernet.INPUT['h3'],
    MIXED: services.SOURCES['mixed84-v1/mixed'],
    HOST: 'fda1d844e5d30294af61fde2a4f27f3cd1c126e94da5200ce69cc030fdbde3a2',
}


def _load(name):
    return json.loads(read(ROOT/name, PINS[name]))


def softnet(samples):
    """Index the same RX observations, never a second set of measurements."""
    result = {}
    seen = set()
    for item in samples:
        if item['session'] != 'plateau-84a':
            continue
        flows = item['flows']
        key = tuple(sorted(x['port'] for x in flows))
        hashes = {x['pair_sha256'] for x in flows}
        require(item['bytes_per_port'] == 256*MIB and item['offer_MiB_s'] == 0
                and not (seen & hashes) and key not in result, 'RX provenance')
        proxy = gro.proxy(flows)
        require(proxy == item['proxy'], 'RX processing')
        seen.update(hashes)
        result[key] = (proxy, {x['port']: x['data_segs_in'] for x in flows})
    require(set(result) == {('ge0',), ('ge1',), ('ge0', 'ge1')}, 'RX coverage')
    return result


def network(data, samples):
    """Aggregate disjoint process counters. Never sum overlapping host ticks."""
    index = softnet(samples)
    flows = {row['id']: row for row in data['rows']}
    result = {}
    for group in review84.physical(data, 256):
        rows = [flows[k] for k in group['ids']]
        side = rows[0]['role']
        ports = tuple(r['port'] for r in rows)
        require(set(ports) <= {'ge0', 'ge1'} and all(
            0 < r[side]['cpu_ns'] and r[side]['mss'] == [1448, 1448] for r in rows),
            'NAS endpoints')
        field = 'data_segs_in' if side == 'rx' else 'data_segs_out'
        counts = {r['port']: r[side]['tcp'][field] for r in rows}
        require(all(n > 0 for n in counts.values()), 'empty TCP window')
        segs = sum(counts.values())
        cpu = sum(r[side]['cpu_ns'] for r in rows)
        ticks = core.ticks(rows[0]['nas_ticks']) if len(rows) == 1 else None
        span = group['span_ns']
        # A fixed-time sensitivity, not a component duration. At the observed
        # dose, one percentage point of a single core is 1% of the body span.
        price = dict(per_tcp_data_segment=span/(100*segs))
        proxy = None
        if side == 'rx':
            proxy, expected = index[ports]
            require(counts == expected, 'different TCP observation')
            price['per_processed'] = span/(100*proxy['processed'])
        name = side + '_' + ('dual' if len(rows) == 2 else ports[0])
        require(name not in result, 'duplicate window')
        result[name] = dict(ids=group['ids'], body_ns=span,
                            overlap_ns=group['common_ns'] if len(rows) == 2 else None,
                            dose_MiB=256*len(rows), sender_retrans=group['total_retrans'],
                            segment_counter=field, segments=segs,
                            endpoint_cpu_ns=cpu, endpoint_cpu_ns_per_segment=cpu/segs,
                            global_ticks_100Hz=ticks, softnet=proxy,
                            sensitivity_ns_for_one_core_point=price)
    require(len(result) == 6, 'network coverage')
    contrasts = {}
    for side in ('tx', 'rx'):
        pair = result[side+'_dual']
        singles = [result[side+'_'+port] for port in ('ge0', 'ge1')]
        require(pair['dose_MiB'] == sum(r['dose_MiB'] for r in singles), 'dose mismatch')
        cost = sum(r['endpoint_cpu_ns'] for r in singles)
        contrasts[side] = dict(
            two_singles_cpu_ns_per_segment=cost/sum(r['segments'] for r in singles),
            concurrent_minus_sequential_endpoint_cpu_ns=pair['endpoint_cpu_ns']-cost,
            concurrent_minus_sequential_body_ns=pair['body_ns']-sum(r['body_ns'] for r in singles))
    return dict(windows=result, same_total_bytes=contrasts)


def rx_work(frames, groups):
    """Successful H3 RX path only. Count DMA API ranges, not DRAM traffic."""
    require(type(frames) is int and type(groups) is int and 0 < groups <= frames, 'group geometry')
    shape = layout()
    return dict(frames=frames, groups=groups, refills=frames,
                map_B=frames*shape['mapped_B'], unmap_B=frames*shape['mapped_B'],
                metadata_zeroed_B=frames*shape['cleared_metadata_B'],
                payload_copy_before_gro_B=0)


def gather(cap, size=sum(GET)):
    """MEM-02 direct/compare.py, for aligned S1 messages with 80 B headers."""
    plan = services.geometry(size, cap)
    require(not plan['outside_s1'] and cap % 16 == size % 16 == 0, 'aligned S1 only')
    # The 64-byte CBC prefix occupies part of the first batch. All messages
    # here exceed the threshold, including any short final READ.
    direct = plan['reads'] * (BATCH - 64)
    stock = plan['size_B'] + 80*plan['reads']
    return dict(size_B=size, read_cap_B=cap, reads=plan['reads'], stock_gather_B=stock,
                direct_gather_B=direct, bypassed_B=stock-direct,
                stock_accept=plan['cbc']+plan['ecb'], message_accept=2*plan['reads'],
                stock_calls=plan['stock_calls'], message_calls=plan['message_calls'])


def services_work(host, mixed):
    shapes = [gather(k*1024, n*MIB) for n in (49, 4097) for k in reversed(CAPS)]
    reference = gather(max(GET))
    require(host['source_kind'] == 'host-functional' and not host['timing_eligible']
            and not host['fit_allowed'], 'host scope')
    for arm in ('stock', 'socket', 'direct', 'both'):
        row = host['arms'][arm]
        prefix = 'direct' if arm in ('direct', 'both') else 'stock'
        accept = 'message' if arm in ('socket', 'both') else 'stock'
        require(row['host_msg'] == reference['reads'] and not row['leaks']
                and row['host_gather'] == reference[prefix+'_gather_B']
                and row['host_accept'] == reference[accept+'_accept']
                and row['host_send'] == row['host_recv'] == reference['stock_accept'],
                'host count mismatch')
    # Reuse the F5 containment check, without adding a guest clock or inferring
    # a physical SMB READ size from the host fixture.
    observation, _ = services._mixed(mixed, {'cases': []})
    return dict(physical_84c=observation,
                pc_envelope_fraction=observation['https_envelope_pc_ns'] /
                                     observation['smb_sink_span_pc_ns'],
                cpu_overlap_ns=None, host_verified_read_cap_B=reference['read_cap_B'],
                conditional_shapes=shapes)


def run():
    return dict(schema='eth06-f6-cross-v1', fit_allowed=False, promotion=False,
                sources=dict(PINS), physical_84a=network(_load(PLATEAU), _load(SOFTNET)),
                conditional_rx_per_frame=rx_work(1, 1),
                services=services_work(_load(HOST), _load(MIXED)),
                limits=[
                    '84a process CPU includes endpoint work and receiver checks. TCP data counters include repeats.',
                    'Whole-host ticks include setup. Dual windows overlap. No per-port GRO or driver CPU attribution.',
                    'One core point at unchanged duration. Per-segment and per-processed prices are alternatives.',
                    'MEM-02 RX ranges assume successful refill and MTU 1500. No wire count derived from TCP.',
                    '84c PC interval encloses HTTPS. No isolated service control or observed AF_ALG counts.',
                    'Host counts check only the 8 MiB cap. Other S1 shapes assume eligibility and one successful pass per operation.'])
