# SPDX-License-Identifier: GPL-3.0-or-later
"""F5 service geometry and independent observations. No fit or device access."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

if __package__.startswith("qk01."):
    from ...mem03.socket.utility import lots, profile
else:
    from mem03.socket.utility import lots, profile
from ..sustained import MIB, NS, require
from ..sustained import depth, review83, review84


# Public extracts only. Pin the evidence used, not a mutable checkout.
SOURCES = {
    'stock-h3-v1/results': 'de5efff7587becb023a19c6aedec620a6a74afab30ee4d589d1104dc2b0e489f',
    'depth-h3-v1/observations': '3f810fd6dc4107e396b557e864caf65d5f0b4dcd4db4351467540980c1a3be95',
    'turn83-v1/limits': '23b926c20b1547759b7412557c7336cb0bf6f493ddb7f6688c6b0912e0765f84',
    'turn83-v1/qd83': '067850e02939e47c3155be987aa3e20f132ff1b2d22f84aeafe1102e2a80d7d9',
    'turn84-v1/qd84': 'd9958bca8b479bd846bc557dc24facc62d72857e543c6321de016e8b898b17b8',
    'turn84-v1/parallel-arm': 'b6727a8688f9bb0a8a9a92da13618badf87ab8f19ca1471346288f4607ddcab3',
    'mixed84-v1/mixed': '6ca63bad6e633b9505535f49888e79b75a6e7c6f5e11e5e294dd875aa215e0be',
    'mixed84-v1/sd1': '36895721ade65e495ca7ce6beb370f5e7aca769360528735de43cd896db22a8b',
    'finalists-v1/validation': '7732d4ec0c01141034dbd7f400a28c76a1054ff14138806dfb34318e66efdac3',
    'f1111-sd1-v1/block01': 'aae145e2c89434bc91a7419a6c733c696e277ba720b37f9eef3ffe466594e34b',
}


def geometry(size_B, max_read_B):
    """Single successful encrypted GET. Assume full READs until the tail.

    Count calls in the MEM-03 S1 scope only, with all non-size checks passed.
    Handles an arbitrary number of full READs without allocating a trace.
    """
    require(type(size_B) is int and 0 < size_B < 2**64, 'object length')
    require(type(max_read_B) is int and 0 < max_read_B <= 8*MIB, 'READ cap')
    full, tail = divmod(size_B, max_read_B)
    count = full + int(bool(tail))
    result = dict(size_B=size_B, max_read_B=max_read_B, reads=count, tail_B=tail,
                  cbc=0, ecb=0, eligible=0, stock_calls=0, message_calls=0, saved_pairs=0)
    for payload, n in ((max_read_B, full), (tail, int(bool(tail)))):
        if not n:
            continue
        cbc, ecb = lots(payload)
        result['cbc'] += n * cbc
        result['ecb'] += n * ecb
        one = profile([payload])
        for key in ('eligible', 'stock_calls', 'message_calls', 'saved_pairs'):
            result[key] += n * one[key]
    result['outside_s1'] = count - result['eligible']
    return result


def cadence(size_B, max_read_B, payload_Bps, publish_every):
    """Sensitivity under constant useful rate and atomic delivery of k READs.

    k controls publication, not queue depth. No CPU, TLS or wire time fitted.
    A final short group is immediately published at the last byte.
    """
    shape = geometry(size_B, max_read_B)
    require(type(payload_Bps) is int and payload_Bps > 0 and
            type(publish_every) is int and publish_every > 0, 'scenario')
    width = max_read_B * publish_every
    full, tail = divmod(size_B, width)
    require(full + bool(tail) <= 65536, 'too many delivery events')
    totals = [i * width for i in range(full + 1)]
    if tail:
        totals.append(size_B)
    times = [(amount*NS + payload_Bps-1)//payload_Bps for amount in totals]
    return dict(payload_Bps=payload_Bps, publish_every=publish_every,
                deliveries=len(times)-1, read_count=shape['reads'], duration_ns=times[-1],
                max_gap_ns=max(b-a for a, b in zip(times, times[1:])),
                **review84.windows(times, totals, times[-1]))


def _stock(data):
    case = data['stock_03']
    predicted = geometry(depth.SIZE, 8*MIB)
    require(case['matched'] and case['postflight_verified'] and case['independent_cleanup']
            and not data['timing_eligible'] and case['provider'] == 'marvell'
            and case['fallback_ops'] == 0 and case['sha256_zero_payload'] == depth.ZERO
            and case['file_bytes'] == depth.SIZE
            and [m*MIB for m in case['read_sizes_MiB']] == list(depth.SHAPE)
            and all(case[k] == predicted[k] for k in ('cbc', 'ecb'))
            and case['read_count'] == predicted['reads'], 'Stock-03 provider replay')
    return dict(provider=case['provider'], profile=case['profile'], reads=case['read_count'],
                cbc=case['cbc'], ecb=case['ecb'], timing_eligible=False)


def _depth(data):
    reads = []
    for row, run in zip(data['rows'], data['runs'], strict=True):
        require(run['id'] == row['id'] and run['verified_release'] and
                run['digest_after_release'] and run['storage_io_delta'] == 0, '81d')
        d = depth.reader(row)
        # Normalize by one full READ at that GET's own average rate.
        # This is a retrospective shape statistic, not observed batching.
        relative_gap = d['max_gap_ns'] * depth.SIZE / (d['duration_ns'] * row['max_read'])
        reads.append(dict(id=d['id'], outstanding=d['max_depth'], duration_ns=d['duration_ns'],
                          max_gap_ns=d['max_gap_ns'], margin_ns=d['margin_ns'],
                          max_gap_in_full_read_periods=relative_gap,
                          min_MiB_s={s: w['MiB_s'] if w else None
                                     for s, w in d['min_MiB_s'].items()}))
    require([x['outstanding'] for x in reads] == [2, 1], 'single 81d order')
    return reads


def _guest(fixed, default, small):
    # First hold one outstanding READ, then replay default client concurrency.
    serial = fixed['results']
    require(fixed['depth'] == 1, 'guest reference depth')
    review83.sizes(serial)
    parallel = review83.concurrent(default, serial)
    comparison = []
    for row, (qd, pauses, gap) in zip(serial, parallel, strict=True):
        shape = geometry(depth.SIZE, row['max_read_MiB'] * MIB)
        require(len(row['rows']) == shape['reads'] and row['digest'] == depth.ZERO,
                'guest reference shape')
        comparison.append(dict(max_read_B=shape['max_read_B'], reads=shape['reads'],
                               single_max_gap_ns=row['maximum_ns'],
                               single_ge_500ms=row['ge_500ms'], default_depth=qd,
                               default_max_gap_ns=gap, default_ge_500ms=pauses))
    probes = review84.guest(small)
    for case, result in zip(small['results'], probes, strict=True):
        cap = case['max_read_KiB']*1024
        require(result['reads'] == geometry(depth.SIZE, cap)['reads'], 'guest small shape')
        result['max_read_B'] = cap
    return dict(turn83=comparison, turn84=probes)


def _mixed(h3, arm):
    """Verify containment at the controlling PC without synchronising i3 clocks."""
    start, stop = h3['first_last_smb_sink_ns']
    a, b = h3['https_pc_envelope_ns']
    require(h3['origin'] == 'physical' and h3['status'] == 'pass' and h3['guarded']
            and h3['returned'] and not h3['storage_io'] and not h3['fit']
            and h3['smb_B'] == depth.SIZE and h3['smb_sha256'] == depth.ZERO
            and h3['tls'] == 'TLSv1.3' and h3['https_B'] == 4*MIB
            and start <= a < b <= stop and h3['https_peer_elapsed_ns'] > 0, '84c')
    physical = dict(smb_sink_span_pc_ns=stop-start, https_envelope_pc_ns=b-a,
                    envelope_end_margin_pc_ns=stop-b,
                    https_duration_peer_ns=h3['https_peer_elapsed_ns'], latency_delta_ns=None)
    guest = []
    for case in arm['cases']:
        tls = case['https']
        first, last = case['sinks_ns'][0], case['sinks_ns'][-1]
        begin, end = case['tls_start_ns'], case['tls_end_ns']
        require(case['guest_root_unchanged'] and case['smb_B'] == depth.SIZE
                and case['smb_sha'] == depth.ZERO and tls['tls'] == h3['tls']
                and tls['bytes'] == h3['https_B'] and tls['sha256'] == h3['https_sha256']
                and first <= begin < end <= last, 'guest containment')
        guest.append(dict(id=case['id'], smb_sink_span_pc_ns=last-first,
                          https_pc_ns=end-begin, owner_checked=case['owner_pid_check']))
    return physical, guest


def _dashboard(validation, block):
    # Two distinct H3 profiles. Do not combine component savings or score F1111.
    cgi = validation['cgi_on_stock']
    require(not validation['fit_allowed'] and cgi['samba'] == 'stock' and
            cgi['requests_each'] == len(cgi['candidate_minus_stock_ms']) == 4 and
            cgi['cgi_cpu_ns'] is None, 'CGI coverage')
    w = block['workload']
    requests = block['dashboard']['requests']
    require(block['status'] == 'admitted' and not block['fit_allowed'] and not block['scored']
            and block['integrity']['files_with_verified_digest'] == len(w['gets']) == 5
            and w['bytes'] == 5*depth.SIZE and w['read_count'] == 5*len(depth.SHAPE)
            and [r['get_ordinal'] for r in requests] == [1, 4], 'F1111 block')
    for r in requests:
        get = w['gets'][r['get_ordinal']-1]
        require(r['http_status'] == 200 and r['end_rel_ns'] - r['start_rel_ns'] ==
                r['duration_ns'] == r['overlap_active_ns'] > 0
                and get['trace_start_rel_ns'] <= r['start_rel_ns'] < r['end_rel_ns']
                <= get['end_rel_ns'], 'dashboard overlap')
    return dict(cgi_on_stock=dict(medians_ms=cgi['https_median_ms'],
                                 pair_deltas_ms=cgi['candidate_minus_stock_ms'], cpu_ns=None),
                f1111_one_block=dict(scored=False, gets=5,
                                    https_median_ns=median(r['duration_ns'] for r in requests),
                                    worker_mean_ms_get=w['phase_summary']['full']['worker_busy_ms']/5))


def report(root):
    """Read only known public extracts. No training or use of the F4 reserve."""
    def read(name):
        blob = (Path(root) / (name+'.json')).read_bytes()
        require(sha256(blob).hexdigest() == SOURCES[name], 'input changed: '+name)
        return json.loads(blob)

    mixed, guest_pair = _mixed(read('mixed84-v1/mixed'), read('turn84-v1/parallel-arm'))
    sd1 = read('mixed84-v1/sd1')['attempt_10']
    require(not sd1['confirmed'] and not sd1['fit'] and
            sd1['bytes_delivered'] < sd1['source_size_B'] == 4097*MIB, 'incomplete SD1')
    guest = _guest(read('turn83-v1/limits'), read('turn83-v1/qd83'), read('turn84-v1/qd84'))
    guest['mixed'] = guest_pair
    h3 = dict(stock03=_stock(read('stock-h3-v1/results')),
              p4_81d=_depth(read('depth-h3-v1/observations')), p4_84c=mixed,
              sd1_10=dict(confirmed=False, reason=sd1['veto']['first']['code'],
                          throughput_MiB_s=None),
              **_dashboard(read('finalists-v1/validation'), read('f1111-sd1-v1/block01')))
    caps = [k*1024 for k in (8192, 4096, 1024, 256)]
    model = dict(geometry=[geometry(size, cap) for size in (depth.SIZE, 4097*MIB)
                           for cap in caps],
                 constant_rate=[dict(max_read_B=cap, **cadence(depth.SIZE, cap, 12*MIB, group))
                                for cap in caps for group in (1, 2)])
    return dict(schema='eth06-f5-services-v1', sources_sha256={k+'.json': v for k, v in SOURCES.items()},
                physical_h3=h3, guest_arm926=guest, sensitivity=model,
                fit_allowed=False, promotion=None, limitations=[
                    'S1 geometry assumes full READs until EOF, no retry and all non-size checks passed.',
                    'Only Stock-03 identifies the provider here. Calls are not CPU time.',
                    '12 MiB/s is an input. Publication groups are hypothetical and independent of QD.',
                    '81d gaps start at GET start. Full READ periods use each observed mean rate.',
                    '84c uses first to last SMB sink. PC envelope includes remote control.',
                    'F1111 has one block. CGI comparison uses stock Samba only.',
                    'Guest clocks are local to the Linux client. No timing transfer to H3.'
                ])
