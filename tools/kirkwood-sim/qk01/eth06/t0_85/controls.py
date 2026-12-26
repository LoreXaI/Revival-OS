# SPDX-License-Identifier: GPL-3.0-or-later
"""Within-boot descriptive observer contrasts. No ranking or prediction input."""
from .. import repeats
from ..f5_84.freeze import PROFILE
from ..f25.clock.decode import require
from .capture import classic, manual_rx

ALLOC = 262144 * 32
PHASES = ('off_before', 't0', 'mixed', 'off_after', 'released')


def metrics(row, case):
    side, layout = case.split('-')
    n = 1 if layout == 'single' else 2
    require(row['direction'] == side.upper() and row['arm'] == ('C' if n == 1 else 'B'),
            'F1 profile')
    f = repeats.window(row)
    times = row['h3_ns']
    require(len(times) == n and all(0 <= repeats.count(a) < repeats.count(b)
                                   for a, b in times), 'H3 clock')
    duration = max(b for a, b in times) - min(a for a, b in times)
    common = min(b for a, b in times) - max(a for a, b in times)
    overlap = common / max(b-a for a, b in times)
    require(overlap >= PROFILE['paired_overlap_min'], 'insufficient overlap')
    return dict(busy_ms_mib=f['cpu_ns_per_MiB']/1e6, irq_mib=f['irq_per_MiB'],
                throughput_mib_s=PROFILE['total_MiB'] * 1e9/duration,
                duration_ns=duration, overlap=overlap,
                **{k: f[k] for k in ('total_retrans', 'bytes_retrans',
                                     'dsack_dups', 'total_rto', 'peer_ooo')})


def contrast(case, rows):
    """One external, already witnessed case. Raw pairs in 'poll' and 'events'."""
    require(case in PROFILE['order'], 'case')
    order = [k for k in PHASES if k != 'mixed' or case == 'rx-single']
    require([r['phase'] for r in rows] == order, 'incomplete controls or wrong order')
    result, banks = {}, {}
    previous = -1
    for row in rows:
        phase = row['phase']
        require(all(row[k] is True for k in ('profile_ok','digest_ok','guard_ok',
                  'return_ok','clocks_ok')), 'external evidence')
        for k in ('boot', 'ifindex', 'profile_id'):
            require(row[k] and row[k] == rows[0][k], 'mixed identity')
        require(row['allocated_B'] == (0 if phase == 'released' else ALLOC),
                'probe memory')
        states = (phase in ('t0', 'mixed'), phase == 'mixed')
        require(row['t0_on'] is states[0] and row['f25_on'] is states[1]
                and ('poll' in row, 'events' in row) == states, 'bank state')
        result[phase] = metrics(row, case)
        require(previous < min(a for a, b in row['h3_ns']), 'phase clock')
        previous = max(b for a, b in row['h3_ns'])
        if states[0]:
            bank = classic(*row['poll'], row['ifindex'])
            if states[1]:
                bank['f25'] = manual_rx(*row['events'])
                require(bank['totals']['rx_desc'] >= bank['f25']['coverage']['rx_data_packets'],
                        'T0 does not cover RX')
                require(bank['stream_sha256'] != banks['t0']['stream_sha256'], 'reused poll stream')
            banks[phase] = bank

    def delta(a, b):
        return {key: value-result[b][key] for key, value in result[a].items()}

    differences = {phase: {ref: delta(phase, ref) for ref in ('off_before','off_after')}
                   for phase in banks}
    return dict(schema='eth06-observer-85-v1', case=case, values=result, banks=banks,
                minus_off=differences, off_drift=delta('off_after','off_before'),
                mixed_minus_t0=delta('mixed','t0') if 'mixed' in banks else None,
                released_minus_allocated=delta('released','off_after'),
                fit_allowed=False, promotion=False)
