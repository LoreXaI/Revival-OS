"""K5 B2 source reduction. Cumulative observations, independent of K5 deltas."""

from math import isfinite


C0 = ('c0_irq_total c0_irq_handled c0_irq_none c0_irq_other c0_irq_snapshots '
      'c0_napi_schedule_calls c0_napi_polls c0_napi_zero_budget c0_napi_repoll_requests '
      'c0_napi_complete_calls c0_poll_without_work c0_tx_reclaimed c0_rx_processed '
      'c0_rx_refilled c0_tx_kick_attempts c0_link_serviced c0_rx_refill_failed').split()
MAC = ('good_frames_sent rx_discard rx_overrun rx_errors tx_errors rx_dropped tx_dropped '
       'rx_packets tx_packets rx_bytes tx_bytes unhandled').split()
COUNTERS = {
    'polls': 'c0_napi_polls', 'complete_calls': 'c0_napi_complete_calls',
    'tx_descriptors': 'c0_tx_reclaimed', 'rx_processed': 'c0_rx_processed',
    'refill_success': 'c0_rx_refilled', 'refill_failed': 'c0_rx_refill_failed',
    'mac_frames': 'good_frames_sent', 'rx_discard': 'rx_discard', 'rx_overrun': 'rx_overrun',
}
MARKERS = {'attempt', 'ethernet-endpoint', 'begin', 'end', 'closed', 'irq-watcher-closed',
           'watcher-closed', 'guard-irq', 'guard-health', 'other'}
EXTENSIONS = ('initial', 'markers', 'before', 'after', 'cache_after')


def require(condition):
    if not condition:
        raise ValueError('inconsistent or unexpected K5 snapshot')


def stamp(seconds):
    if seconds is None:
        return None
    require(type(seconds) in (float, int) and isfinite(seconds) and seconds >= 0)
    return round(seconds * 10**9)


def optional(row, **why):
    row['missing_reason'] = {k: why.get(k, 'not_recorded') for k, v in row.items() if v is None}
    return row


def cache(source):
    if not source:
        return None
    return {protocol: optional({key: source[protocol + '-data'].get(key)
                                for key in ('page_bytes', 'pages', 'resident')})
            for protocol in ('smb', 'nfs') if protocol + '-data' in source}


def disk(scope, stats, state):
    return optional(dict(controller_id='pcie_7042', port=None, scope=scope,
                         state=state, read_sectors=stats[2] if len(stats) > 2 else None,
                         write_sectors=stats[6] if len(stats) > 6 else None),
                    port='array' if scope == 'md' else 'unknown')


def snapshot(point):
    if not point:
        return None
    link = point.get('port_eth0') or {}
    irq = point.get('irq') or {}
    storage = [disk('md', point.get('array_stat') or [], point.get('sync_action'))]
    for i, member in enumerate(point.get('members') or []):
        storage.append(disk(f'member{i}', member.get('stat') or [], member.get('state')))
    return optional(dict(
        uptime_ns=stamp(point.get('uptime')), uptime_end_ns=stamp(point.get('uptime_end')),
        coherent=point.get('coherent'), clk_tck=point.get('clk_tck'),
        cpu_ticks=point.get('cpu'), mem_available_kib=point.get('mem_available_kib'),
        irq=optional({'30': link.get('irq'), '35': irq.get('storage'), '37': irq.get('cesa')}),
        ethernet=optional({k: link.get(k) for k in C0 + MAC}), storage=storage,
        degraded=point.get('degraded'), mismatch_cnt=point.get('mismatch_cnt'),
        ext4_errors=point.get('ext4_errors')))


def observed(phase, events, case):
    markers = []
    for index, event in enumerate(events):
        name = event.get('marker')
        nas_ns = stamp(event.get('nas_s'))
        if event.get('nas_uptime_cs') is not None:
            nas_ns = event['nas_uptime_cs'] * 10**7
        tags = {}
        if name in ('guard-irq', 'guard-health'):
            tags['sample'] = event['sample']
            if name == 'guard-irq':
                tags['irq_30'] = event.get('irq')
        markers.append(optional(dict(
            ordinal=index, marker=name if name in MARKERS else 'other',
            client_ns=event.get('client_ns', stamp(event.get('client_s'))), send_ns=stamp(event.get('host_send_s')),
            nas_ns=nas_ns, rc=event.get('rc'), **tags)))
    initial = optional(dict(
        cold_start=phase.get('cold_start'), warm_verified=phase.get('warm_verified'),
        planned_ns=stamp(case.get('seconds')), cache=cache(phase.get('cache_before'))))
    return dict(initial=initial, markers=markers, before=snapshot(phase.get('before')),
                after=snapshot(phase.get('after')), cache_after=cache(phase.get('cache_after')))


def nat(value):
    return type(value) is int and value >= 0


def shape(row, keys, numeric=(), **reasons):
    require(set(row) == set(keys) | set(numeric) | {'missing_reason'})
    require(row['missing_reason'] == {k: reasons.get(k, 'not_recorded')
                                      for k in row if row[k] is None})
    require(all(row[k] is None or nat(row[k]) for k in numeric))


def check_cache(samples):
    if samples is None:
        return
    require(set(samples) <= {'smb', 'nfs'})
    for values in samples.values():
        shape(values, (), ('pages', 'resident', 'page_bytes'))
        if None not in (values['resident'], values['pages']):
            require(values['resident'] <= values['pages'])


def check_point(point):
    if point is None:
        return
    shape(point, ('coherent', 'cpu_ticks', 'irq', 'ethernet', 'storage'),
          ('uptime_ns', 'uptime_end_ns', 'clk_tck', 'mem_available_kib', 'degraded',
           'mismatch_cnt', 'ext4_errors'))
    require(point['coherent'] is None or type(point['coherent']) is bool)
    cpu = point['cpu_ticks']
    require(cpu is None or (type(cpu) is list and 8 <= len(cpu) <= 10 and all(map(nat, cpu))))
    shape(point['irq'], (), ('30', '35', '37'))
    shape(point['ethernet'], (), C0 + MAC)
    require(1 <= len(point['storage']) <= 3)
    for i, d in enumerate(point['storage']):
        shape(d, ('controller_id', 'port', 'scope', 'state'), ('read_sectors', 'write_sectors'),
              port='array' if i == 0 else 'unknown')
        require(d['controller_id'] == 'pcie_7042' and d['port'] is None
                and d['scope'] == ('md', 'member0', 'member1')[i])
        require(d['state'] in (None, 'idle', 'check', 'resync', 'repair', 'in_sync', 'faulty'))


def validate(w):
    initial = w['initial']
    shape(initial, ('cold_start', 'warm_verified', 'cache'), ('planned_ns',))
    require(all(initial[key] is None or type(initial[key]) is bool
                for key in ('cold_start', 'warm_verified')))
    check_cache(initial['cache'])
    check_cache(w['cache_after'])
    for i, event in enumerate(w['markers']):
        numeric = ['client_ns', 'nas_ns', 'send_ns']
        if event['marker'] in ('guard-irq', 'guard-health'):
            numeric.append('sample')
            if event['marker'] == 'guard-irq':
                numeric.append('irq_30')
        shape(event, ('ordinal', 'marker', 'rc'), numeric)
        require(event['ordinal'] == i and event['marker'] in MARKERS)
        require(event['rc'] is None or type(event['rc']) is int)
        if None not in (event['client_ns'], event['send_ns']):
            require(event['send_ns'] <= event['client_ns'])
    a, b = w['before'], w['after']
    check_point(a)
    check_point(b)
    if w['status'] != 'success':
        return
    require(a and b and a['coherent'] and b['coherent'] and a['clk_tck'] == b['clk_tck'] == 100)
    for bound, point in (('start', a), ('end', b)):
        require((point['uptime_ns'] + point['uptime_end_ns']) // 2 == w['counter_' + bound + '_ns'])
        require(point['ethernet']['c0_irq_snapshots'] == 0)
        require(point['storage'][0]['state'] == w['md_state'])
    for marker, bound in (('begin', 'start'), ('end', 'end')):
        require([e['client_ns'] for e in w['markers'] if e['marker'] == marker] == [w[bound + '_ns']])
    for key, vector in w['irq'].items():
        require(b['irq'][key] - a['irq'][key] == vector)
    for out, key in COUNTERS.items():
        require(b['ethernet'][key] - a['ethernet'][key] == w[out])
    cpu = [y - x for x, y in zip(a['cpu_ticks'], b['cpu_ticks'], strict=True)]
    require(sum(cpu[i] for i in (0, 1, 2, 5, 6)) * 10**7 == w['counter_busy_ns'])
    require(cpu[6] * 10**7 == w['softirq_ns'])
    for lo, hi, d in zip(a['storage'], b['storage'], w['storage'], strict=True):
        require(lo['scope'] == hi['scope'] == d['scope'])
        require(hi['read_sectors'] - lo['read_sectors'] == d['read_sectors'])
