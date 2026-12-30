# SPDX-License-Identifier: GPL-3.0-or-later
"""TX-RECLAIM-01: NAS receiver, peer TLP. No transport, timing fit or guest."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if (HERE.parents[1] / 'sim07c').is_dir():
    sys.path.insert(0, str(HERE.parents[1]))

from sim07c import mss, timers
from asym01 import budget, study

ARCHIVE = Path(mss.__file__).resolve().parents[3] / 'wiki/docs/testing/evidence/sim07c/v1'
PINS = {
    'mss': '4e900fa63ed1f4d667be6c99026b952a714a8b8b43ffee46f3e2e127c5a3100f',
    'timers': '0fdd5439cc2a73458eeff5fa37bc8e95fca9a2f858ad04ccf24e7218c8f3bcd6',
}
MSS = study.MSS
RETURN = 10_720  # ASYM-01 study.run, ns, no queue
SIZES = (1056, 1184, 1128, 112)


def replay():
    def read(name):
        blob = (ARCHIVE / (name + '.json')).read_bytes()
        if sha256(blob).hexdigest() != PINS[name]:
            raise ValueError(name)
        return json.loads(blob)

    g6 = mss.report(read('mss'))
    g7 = timers.report(read('timers'))
    branches = defaultdict(Counter)
    arms = Counter()
    for row in g7['rows']:
        if 'hold' in row:
            h = row['hold']
            arms[f"{h['ticks']}tick/{h['copies']}copy"] += 1
        for e in row['episodes']:
            key = reason(e['queued_B'], e['credit_B'], e['mss'])
            if e['branch'] != ('N' if key == 'new' else 'R'):
                raise ValueError('unexpected guest branch')
            branches[key][str(e.get('length_B', e.get('new_B')))] += 1
    return dict(sha256=PINS, G6=g6['by_mode'], G7=dict(events=g7['events'],
                firings=g7['firings'], lengths_B=branches, hold=arms))


def reason(head, credit, mss=MSS):
    """Assume positive payload and a sendable head whenever it fits."""
    if head == 0:
        return 'no_data' if credit else 'both_exhausted'
    if credit < min(head, mss):
        return 'no_credit'
    return 'new'


def poll(n, finish=False, earlier=False):
    """One pending RX. Optional earlier RX establishes a moderation deadline."""
    t = 32_000 if earlier else 0
    events = ([(0, 'data')] if earlier else []) + [(t, 'data')]
    if n:
        events.extend([(t, 'tx')] * (n-1) + [(t, 'last')])
    seen = defaultdict(list)
    r = budget.simulate(events, coal=study.COAL, finish=finish, audit=True,
                        residence=seen)
    return dict(delivery_ns=seen['data'][-1], drain_ns=r['end_ns'] - t,
                tx_wait_ns=r['tx_wait_max_ns'], repoll=r['repoll'])


def paths(n):
    base = poll(n)
    # Reorder just RX and the first TX service block. Conserve total work.
    first = poll(0)['delivery_ns']
    return dict(native=base, extra=poll(n, True), guard=poll(n, 'guard'),
                rx_first=dict(delivery_ns=first, drain_ns=base['drain_ns']),
                after_previous_rx=poll(n, earlier=True))


def race(rx, *, gap=0, delay=0, reader=0, phase=None, due=32_000,
         head=0, credit=MSS, clone=False, other_recovery=False):
    """Times relative to last RX input, only cumulative ACK covers the tail."""
    cumulative = max(rx, gap) + delay
    update = max(cumulative, reader)
    def peer(t):
        t += RETURN
        if phase is None:
            return t
        return t + (phase - t) % study.PERIOD

    ack = peer(cumulative)
    if other_recovery:
        outcome = 'outside_TLP'
    elif ack == due:
        outcome = 'tie'
    elif ack < due:
        outcome = 'acked'
    else:
        outcome = reason(head, credit)
        if clone and outcome != 'new':
            outcome = 'rearm'
    return dict(ack_ns=ack, usable_window_ns=peer(update),
                margin_ns=due-ack, outcome=outcome)


def signature(size):
    # A continuous train, arbitrary phase, no cuts within a segment.
    blocks = next(k for k in range(1, 182) if k * 65536 % MSS == size)
    phase = (65536-size) % MSS
    return dict(blocks_64KiB=blocks, skip_B_from_last_block=phase,
                no_data=dict(head_B=0, credit_B=MSS),
                no_credit=dict(head_B=MSS, credit_B=0))


def matrix():
    p = {str(n): paths(n) for n in (0, 1, 16, 64, 75, 94)}
    samples = {}
    for mode, kw in {
        'direct': {}, 'delayed': dict(delay=1_000_000),
        'gap': dict(gap=96_000), 'reader': dict(reader=1_000_000),
        'grouped': dict(phase=96_000), 'cross_phase': dict(phase=32_000),
        'late_deadline': dict(due=60_000), 'credit': dict(head=MSS, credit=0),
        'additional': dict(head=MSS, credit=MSS),
        'recovery': dict(other_recovery=True), 'clone': dict(clone=True),
    }.items():
        samples[mode] = {k: race(v['delivery_ns'], **kw) for k,v in p['75'].items()}
    # TLP can only change sides strictly inside the open ACK interval.
    intervals = {}
    for stage in ('delivery_ns', 'drain_ns'):
        times = {k: v[stage] + RETURN for k,v in p['75'].items()}
        intervals[stage] = dict(peer_arrivals_ns=times, deltas_vs_native_ns={
            k: v-times['native'] for k,v in times.items()})
    return dict(guest=replay(), mss_B=MSS, ack_return_ns=RETURN,
                peer_period_ns=study.PERIOD, rx_period_ns=study.COAL,
                signatures={str(s): signature(s) for s in SIZES},
                ambiguous_3552_B=[[1184]*3, [1128,1184,1240]],
                poll=p, cases_75=samples, thresholds_75=intervals)


if __name__ == '__main__':
    print(json.dumps(matrix(), sort_keys=True, indent=2))
