# SPDX-License-Identifier: GPL-3.0-or-later
"""F6 synthetic sensitivity, separate from the post-hoc 85 and QK-TCP replay."""
from bisect import bisect_right
from collections import Counter
from itertools import product
import json
from pathlib import Path

from . import geometry
from .t0_85.reduce85 import lag, read, require

ROOT = Path(__file__).resolve().parents[4] / 'wiki/docs/testing/evidence/eth06'
PINS = {
    'qk-tcp-v1/condition01.json': '0123f683ced5d9dd3d1e948f17aec80d7171b73e2634e2da0ea847059f5324fe',
    't0-85-v1/ack.json': 'b910c3ffe88e2cd72123381ffa101c1b39caa7bea8fc2081f427ca1a2c11067b',
    't0-85-v1/observed.json': '59f4a832bb27a9042e57762107e0333028024cae797bb4a1f919b8b8b47d75d1',
}
PERIOD = geometry.predict('64')['period_ns']
MS = 1_000_000


def probe(srtt_us, hz, packets_out, phase):
    """Eligible SACK Open sender, fresh arm at t=0, 200 ms min and RTO cap.

    tcp_output.c:tcp_schedule_loss_probe, Linux 6.12.119. Ideal tick boundary,
    no timer wheel slack, contention or partial ACK rearming the timer.
    This is a hypothetical peer. The H3 clock cannot supply these quantities.
    """
    require(srtt_us > 0 and hz in (100, 250, 1000) and packets_out > 0 and 0 <= phase < 4,
            'probe inputs')
    tick = 10**9 // hz
    us = min(200000, 2 * srtt_us + (200000 if packets_out == 1 else 2000))
    return ((1000 * us + tick - 1) // tick) * tick - phase * tick // 4


def race(expiry, before, deferred, reverse, quick=False):
    """Synthetic shared clock, offsets in ns from original peer tail departure.

    At expiry the sender can repeat the tail only if no fresh payload is
    available and the original has left its queue. Stop at the next release.
    An ideal early ACK removes only deferral after the ACK becomes schedulable.
    """
    require(expiry > 0 and min(before, deferred, reverse) >= 0, 'clock')
    transit = 100_000
    driver = transit + before + (0 if quick else deferred)
    applied = driver + reverse
    if expiry >= PERIOD:
        return 'outside_burst'
    if expiry == applied:
        return 'tie'
    if expiry > applied:
        return 'ack_first'
    # Counterfactual first ACK in the absence of another copy. A real second
    # arrival can itself advance ACK generation and change the observed lag.
    if expiry + transit == driver:
        return 'tie'
    return 'repeat_before_driver' if expiry + transit < driver else 'repeat_after_driver'


def response(natural, duplicate, reaction):
    """Two competing ACK paths. Natural is counterfactual if the copy wins.

    The delayed ACK can be superseded. If already submitted, it can also
    reach the driver first while the duplicate initiates a separate DSACK.
    """
    require(min(natural, duplicate, reaction) > 0, 'non-positive interval')
    triggered = duplicate + reaction
    return dict(first=min(natural, triggered), duplicate=duplicate,
                order=('tie' if natural == triggered else
                       'copy' if triggered < natural else 'natural'))


def ambiguity():
    # Fixed synthetic examples, independent of validation clocks. No option
    # bytes or identities can be recovered from ACK timing alone.
    triggered = response(40000000, 4000000, 50000)
    pending = response(4050000, 4000000, 150000)
    require(triggered['first'] == pending['first'], 'arrival tie')
    return dict(duplicate_first=triggered, already_in_progress=pending,
                unit='ns', scope='Same first ACK time, different causes. No second ACK model.')


def ack_grid():
    # Keep one tail in a multi-packet flight distinct from a single packet left.
    rows = []
    for packets, hz in product((1, 2), (100, 250, 1000)):
        counts, early_counts = Counter(), Counter()
        improved = Counter()
        for srtt, phase, cause, extra in product((125, 500, 2000), range(4),
                ('pre_stack', 'ack_deferral', 'reverse_path'), (0, MS, 4*MS, 8*MS)):
            deadline = probe(srtt, hz, packets, phase)
            path = (100_000 + (extra if cause == 'pre_stack' else 0),
                    extra if cause == 'ack_deferral' else 0,
                    100_000 + (extra if cause == 'reverse_path' else 0))
            base = race(deadline, *path)
            early = race(deadline, *path, quick=True)
            counts[base] += 1
            early_counts[early] += 1
            if base.startswith('repeat_') and early == 'ack_first':
                improved[cause] += 1
        rows.append(dict(packets_out=packets, hz=hz, scenarios=sum(counts.values()),
                         reference=dict(counts), ideal_early_ack=dict(early_counts),
                         avoided_with_ideal_early_ack=dict(improved)))
    return dict(rows=rows, srtt_us=[125, 500, 2000], elapsed_tick_quarters=[0, 1, 2, 3],
                added_delay_ms=[0, 1, 4, 8], baseline_ns=dict(forward=100000,
                pre_stack=100000, ack_deferral=0, reverse_path=100000),
                burst_period_ns=PERIOD, scope='Factorial grid counts with zero delay repeated per cause. No probabilities or timer inferred.',
                timer='Ideal tick boundaries. Fresh SACK Open arm, min RTO and cap 200 ms. No partial ACK rearm.',
                intervention='Remove pending ACK deferral only, an optimistic bound on a one-shot TCP_QUICKACK.',
                exclusions='No new data, outstanding probe, queued clone or recovery before expiry.')


def tx_pause(flows, slots, pause_ms, phase, shared=False):
    """One paused flow. Stall service or stall execution with identical deadlines.

    One slot holds one complete 64 KiB write until service ends. Service takes
    1 ms/block. Writer blocks only when all slots are occupied. No TCP autotune.
    Shared pause prevents both producers from executing while queues are empty.
    """
    require(flows in (1, 2) and slots >= 1 and pause_ms >= 0 and 0 <= phase < 16, 'TX profile')
    rate = 4 // flows
    period = PERIOD * flows
    start = (64 + phase) * period
    resume = start + pause_ms * MS
    accepted, drained, late = [], [], []
    for i in range(512 // flows):
        target = period * i
        enter = max(target, accepted[-1] if accepted else 0)
        if shared and start <= enter < resume:
            enter = resume
        late.append(enter - target)
        done = max(enter, drained[i-slots] if i >= slots else 0)
        service = max(done, drained[-1] if drained else 0)
        if start <= service < resume:
            service = resume
        accepted.append(done)
        drained.append(service + MS)
    gap = max(b-a for a, b in zip(accepted, accepted[1:]))
    # Reuse the turn 85 lower bound. CPU is deliberately unavailable.
    bound = lag(dict(rate_MiB_s=rate, start_ns=0, MiB=32//flows, cpu_ns=None,
                     progress_ns=accepted[15::16], lag_ns=max(late), gap_ns=gap))
    return dict(max_lag_ns=max(late), lower_bound_ns=bound['lower_bound_ns'],
                delivery_lag_ns=max(t-i*period for i, t in enumerate(drained)),
                max_pending_B=65536*max(i+1-bisect_right(drained, a)
                                        for i, a in enumerate(accepted)))


def tx_grid():
    rows = []
    for flows, pause, slots in product((1, 2), (100, 200, 400), (1, 4, 16)):
        phases = [tx_pause(flows, slots, pause, p) for p in range(16)]
        first = phases[0]
        require(all(all(row[k] == first[k] for k in ('max_lag_ns', 'delivery_lag_ns',
                                                     'max_pending_B')) for row in phases),
                'phase dependence beyond marker sampling')
        shared = tx_pause(flows, slots, pause, 0, shared=True)
        rows.append(dict(flows=flows, pause_ms=pause, slots=slots,
                         max_lag_ns=first['max_lag_ns'], delivery_lag_ns=first['delivery_lag_ns'],
                         max_pending_B=first['max_pending_B'],
                         marker_visible_phases=sum(r['lower_bound_ns'] > 0 for r in phases),
                         marker_max_bound_ns=max(r['lower_bound_ns'] for r in phases),
                         shared_lag_each_ns=shared['max_lag_ns']))
    return dict(rows=rows, phases=16, aggregate_MiB_s=4, aggregate_MiB=32, service_ns=MS,
                scope='One flow blocked, sibling unaffected. Shared pause stops all aligned writers.',
                slots='64 KiB each. Delivery lag from scheduled release to service end. Absolute deadlines.',
                limit='Slots are payload units, not socket buffer memory. No congestion control.')


def diagnosis():
    """Never use historical results to set sweep parameters, thresholds or policy."""
    guest, ack, observed = [json.loads(read(ROOT/k, v)) for k, v in PINS.items()]
    grouped = {}
    for case, row in zip(guest['cases'], guest['rows'], strict=True):
        if case['size'] in (65536, 123080):
            tail = geometry.hypothesis(case['size'], 1448)['last_B']
            histogram = row['trace']['repeated_hist']
            require(not histogram or histogram == {str(tail): 1}, 'unexpected repeat')
            grouped.setdefault(str(case['size']), Counter())[case['mode']] += bool(histogram)
    duplicate, = ack['repeats']
    block, rest = divmod(duplicate['end_B'], ack['block_B'])
    require(not rest and duplicate['other_poll'] and not duplicate['covered_before_repeat'],
            'local boundary')
    delta = ack['first_tail_to_ack_ns'][block-1] - duplicate['elapsed_ns']
    require(delta > 0, 'driver order')
    tx = {str(w['index']): [{k: d[k] for k in ('max_lag_ns', 'lower_bound_ns',
          'max_block_gap_ns', 'rto')} for d in w['diagnostic']]
          for w in observed['windows'] if w['index'] in (4, 15)}
    return dict(post_hoc=True, guest_repeated_cases_out_of_two={k:dict(v) for k,v in grouped.items()},
                rx=dict(block_1based=block, repeat_B=duplicate['length_B'],
                        repeat_before_driver_ack_ns=delta, peer_expiry_ns=None),
                tx_excluded=tx, source_sha256=PINS)


def run():
    return dict(schema='eth06-f6-ack-v1', fit_allowed=False, promotion=False,
                source_kind='synthetic', live_allowed=False,
                decision='Keep native ACK and buffer policies. Seek pending ACK and queue occupancy evidence first.',
                ack=ack_grid(), reverse=ambiguity(), tx=tx_grid(), historical=diagnosis(),
                references=['Linux 6.12.119 net/ipv4/tcp_output.c tcp_schedule_loss_probe and tcp_send_loss_probe',
                            'net/ipv4/tcp.c __tcp_sock_set_quickack, include/net/tcp.h',
                            'eth06/geometry.py and eth06/t0_85/reduce85.py lag'],
                tests_needed=[
                    'Peer per-socket timer arm, packets_out, fire, original and repeat sequence. No cross-clock subtraction.',
                    'NAS receive, ACK scheduled, application read and driver entry. An earlier forced ACK needs a pending ACK.',
                    'TX deadline, write entry and exit, sleep and recovery on the same socket clock. Compare sibling progress.',
                    'Count queue memory, confirmed delivery, ACK load and IRQ before any change.'])


if __name__ == '__main__':
    print(json.dumps(run(), sort_keys=True, indent=2))
