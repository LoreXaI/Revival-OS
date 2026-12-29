"""Excluded REF Direct120. Observations only, no authority to admit a window.

PC send/reply bounds include the SSH channel, remote work and reader polling.
NAS uptime is used only for differences within one role. ETH is interface-wide.
"""
import json
from statistics import median


def require(condition, label):
    if not condition:
        raise ValueError(label)


def phase(send, reply, start, end):
    require(send <= reply and start < end, 'interval')
    if reply < start:
        return 'before'
    if send > end:
        return 'after'
    if start < send and reply < end:
        return 'inside'
    return 'boundary'


def span(a, b):
    elapsed = b['uptime_cs'] - a['uptime_cs']
    delta = b['irq'] - a['irq']
    require(elapsed > 0 and delta >= 0, 'nonmonotone ETH')
    return dict(samples=[a['sample'], b['sample']], delta=delta,
                elapsed_cs=elapsed, irq_per_s=100 * delta / elapsed)


def intervals(rows):
    by_phase = {}
    for key in ('before', 'inside', 'after', 'boundary'):
        selected = [r for r in rows if r['phase'] == key]
        if not selected:
            continue
        elapsed = [r['rpc_ns'] for r in selected]
        data = dict(n=len(selected), median_ns=median(elapsed), max_ns=max(elapsed))
        if key != 'boundary' and len(selected) > 1 and 'irq' in selected[0]:
            data['eth'] = span(selected[0], selected[-1])
        by_phase[key] = data
    return by_phase


def samples(events, role, start, end):
    raw = events[role]['samples']
    require(raw and events[role]['rc'] == 255, 'interrupted reader')
    rows = []
    for i, x in enumerate(raw, 1):
        send, reply = x['host_send_ns'], x['host_reply_ns']
        tick = x['nas_uptime_cs']
        require(x['sample'] == i and x['guard_identity'] == raw[0]['guard_identity'],
                'observer identity or sequence')
        if rows:
            require(send >= raw[i-2]['host_reply_ns'] and tick > rows[-1]['uptime_cs'],
                    'observer clock')
        item = dict(sample=i, phase=phase(send, reply, start, end),
                    send_from_get_ns=send-start, reply_from_get_ns=reply-start,
                    rpc_ns=reply-send, uptime_cs=tick)
        for key in ('unhandled', 'unhandled_state', 'count', 'count_decreased',
                    'last_changed', 'last_unhandled_ms'):
            item[key] = x[key]
        if role == 'irq':
            item['irq'] = x['irq']
            if rows:
                step = span(rows[-1], item)
                require(step['delta'] == x['irq_delta'] and
                        step['elapsed_cs'] == x['elapsed_cs'], 'ETH delta')
                # A delta ending inside GET can still start outside GET.
                step['phase'] = phase(raw[i-2]['host_send_ns'], reply, start, end)
                item['since_previous'] = step
        else:
            require(len(x['smart']) == len(x['attributes_s']) == 2, 'health members')
            require(all(x['observed_s']-t == m['age_s']
                        for m,t in zip(x['smart'], x['attributes_s'])), 'attribute age')
            item.update(publication_age_s=x['observed_s']-x['published_s'],
                        smart=[{k: m[k] for k in ('age_s', 'firmware', 'health')}
                               for m in x['smart']])
        rows.append(item)
    return dict(samples=rows, phases=intervals(rows),
                first_rpc_ns=rows[0]['rpc_ns'], without_first=intervals(rows[1:]))


def eth_bounds(rows):
    before, inside, after = ([x for x in rows if x['phase'] == k]
                             for k in ('before', 'inside', 'after'))
    require(before and len(inside) >= 2 and after, 'unbracketed ETH')
    lower = span(inside[0], inside[-1])
    upper = span(before[-1], after[0])
    require(lower['delta'] <= upper['delta'], 'invalid bounds')
    return dict(inner=lower, outer=upper, get_delta_range=[lower['delta'], upper['delta']])


def initial(pair, census, start):
    require(len(pair['rows']) == len(census) == 1, 'expected only initial sample')
    row = pair['rows'][0]
    worker = row['nas']['worker']
    require(all(worker[k] == census[0][k] for k in ('pid', 'start')) and
            row['nas']['tcp']['inode'] == census[0]['socket_inode'], 'NAS worker')
    out = {}
    for side, other in [('nas', 'pc'), ('pc', 'nas')]:
        x = row[side]
        tcp = x['tcp']
        system = x['system']
        require(x['marker'] == 'first' and
                system['send_ns'] <= system['reply_ns'] < start and
                tcp['local_port'] == row[other]['tcp']['peer_port'], 'pre-GET endpoint')
        out[side] = dict(tcp={k:tcp[k] for k in ('total_retrans', 'total_rto',
                         'bytes_retrans', 'dsack_dups', 'data_segs_out', 'bytes_sent')},
                         worker_ticks=[x['worker'][k] for k in ('user', 'system')],
                         reply_before_get_ns=start-system['reply_ns'])
    return out


def observe(child, start, end):
    """Call after verification of the enclosing manifests. PC times in ns."""
    def read(name):
        return json.loads((child / (name + '.json')).read_bytes())

    record = read('transport')
    require(record['status'] == 'interrupted' and not record['timing_eligible']
            and not record['fit_allowed'], 'excluded only')
    irq = samples(record['events'], 'irq', start, end)
    health = samples(record['events'], 'health', start, end)
    return dict(use='interrupted observers, global ETH only, no endpoint deltas',
                irq=irq, health=health, eth_bounds=eth_bounds(irq['samples']),
                initial_only=initial(read('endpoint-pair'), read('census'), start))
