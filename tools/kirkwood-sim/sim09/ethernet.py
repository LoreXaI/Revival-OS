"""SIM-09, GE0. Reuse TX-RECLAIM-01 without fitting any measured duration.

R = independent receive notification, T = TxBuffer, E = TxEnd. A collection
is a register snapshot. Several bits may share one IRQ, and a poll may
collect more bits. Never replay a TX-triggered poll as an independent R.
"""
from hashlib import sha256
import json
from pathlib import Path

from txreclaim01 import model, race

EVIDENCE = Path(__file__).resolve().parents[3] / 'wiki/docs/testing/evidence'
SOURCE = 'tx-reclaim-01/v1/observed.json'
SHA = 'd1e211c1d18d74bfab6bca1bffe2ae5e30e80b528f0c14e74ebc0a2e1c3ae6db'
POLICIES = ('ref', 'guard', 'coal-64-T', 'coal-64-both', 'coalfirst-64-T', 'coalfirst-64-both')
ORDER = ('empty', 'E', 'T', 'ET', 'R', 'ER', 'TR', 'ETR')
RX = model.delay(250)
TX = model.delay(64)


def _require(test, context):
    if not test:
        raise ValueError(context)


def _observed(receive):
    """Same excluded diagnostic run, two reductions. Entire trace, not steady."""
    raw = (EVIDENCE / SOURCE).read_bytes()
    _require(sha256(raw).hexdigest() == SHA, 'TX reduction changed')
    source = json.loads(raw)
    row = receive['ge0']['ge0-01/1']
    obs = row['observed']
    d = obs['driver']
    hr = source['ge0_diag']
    w = hr['work']
    _require(tuple(source['exclusive_order']) == ORDER and source['fit_allowed'] is False
             and row['excluded'] and row['profile'] == 'obs' and hr['diagnostic_only']
             and hr['lost'] == 0 and obs['mask'] == hr['mask'] == 963
             and obs['trace_span_ns'] == hr['duration_ns'] and obs['events'] == hr['events']
             and w['polls'] == d['poll']['n'] and w['duration_ns'] == d['poll']['sum_ns']
             and hr['kicks']['calls'] == d['kick']['n']
             and hr['kick_ns_inclusive'] == d['kick']['sum_ns']
             and w['tx_reclaimed'] == d['tx_reclaimed'] and w['rx'] == d['rx'],
             'GE0 mixed scopes')
    counts = {}
    for name in ('irq', 'poll'):
        group = hr['causes'][name]
        bits = dict(zip(ORDER, group['exclusive'], strict=True))
        _require(sum(bits.values()) == group['collections'], 'missing causes')
        counts[name] = dict(collections=group['collections'],
                            R_without_E=bits['R'] + bits['TR'],
                            E_only=bits['E'], ET_without_R=bits['ET'],
                            all_E=group['E'])
    _require(counts['irq']['collections'] == d['irq_entries'], 'IRQ scope')
    rx_start = hr['profiles']['rx_only']
    return dict(source=SOURCE, sha256=SHA, window='ge0-01/1', diagnostic_only=True,
                scope='whole_trace', collections=counts,
                guard_read_opportunities=sum(x['R_without_E'] for x in counts.values()),
                frame_irq_separate=row['counts']['GE0_irq'],
                tx_work_only_polls=d['by_nonzero_work']['tx']['n'],
                kick_calls=d['kick']['n'], kick_enable=hr['kicks']['enable_issued'],
                tx_reclaimed=w['tx_reclaimed'],
                reclaimed_after_rx_only_entry=rx_start['tx_reclaimed'],
                of_which_found_tx_during_poll=rx_start['reclaimed_in_polls_finding_tx'],
                avoidable_irq=None, isolated_read_cost_ns=None, net_cpu_gain=None)


def _paired(**schedule):
    """The same offers and independent RX clock feed each causal replay."""
    rows = [model.run(policy, **schedule) for policy in POLICIES]
    ref, guard = rows[:2]
    # model.run sorts cause letters. H3 guard omits the command read only
    # for main RX without END, even if a separate TX completion is present.
    skipped = ref.get('cause_R', 0) + ref.get('cause_RT', 0)
    _require({**guard, 'command_reads': guard['command_reads'] + skipped} == ref,
             'guard changed work, kick or timing')
    _require(all(x.get('blocked_offers', 0) == 0 and x['sent'] == schedule['n']
                 and x['desc'] == ref['desc'] for x in rows), 'unequal accepted offers')
    return rows


def _case(**schedule):
    rows = _paired(**schedule)
    return dict(offers=schedule, guard_reads_omitted=rows[0]['command_reads'] - rows[1]['command_reads'],
                irq=[x['irq'] for x in rows], polls=[x['polls'] for x in rows],
                tx_tail_max_lag_ns=[x['max_lag_ns'] for x in rows],
                merged_polls_with_E=[sum(v for k, v in x.items()
                                         if k.startswith('cause_') and 'E' in k) for x in rows])


def _crossover():
    """Isolate an empty queue. Relative to E, T is visible after lead.
    For deferred T alone the first poll misses T iff wait < lead+TX.
    When E is also deferred, T joins E inside the shared window.
    The first-immediate gate has different boundaries. At ties both
    pre-scheduled notifications precede the poll in this heap.
    """
    lead = 1000
    waits = [lead-1, lead, 5000, TX-1, TX, TX+lead-1, TX+lead]
    table = []
    for wait in waits:
        rows = _paired(n=1, rx=0, end_lead=lead, irq_wait=wait)
        irq = [x['irq'] for x in rows]
        expected = [1 + (wait < offset) for offset in (lead, lead, TX+lead, 0, lead, TX)]
        _require(irq == expected, 'isolated notification timing')
        table.append(irq)
    return dict(E_lead_ns=lead, wait_ns=waits, irq_by_wait=table,
                delayed_T_only_extra_irq_wait_ns_half_open=[lead, lead+TX])


def _loss():
    """Dropping T and E is an adversarial control, never a TX64 feature."""
    rows = {}
    for gap in (RX, 2*RX, 0):
        for mode in ('ref', 'quiet'):
            trial = model.run(mode, n=100, seg=20, period=247000, rx=gap)
            rows[f'{mode}@{gap}'] = {k:trial.get(k, 0) for k in (
                'sent', 'blocked_offers', 'max_lag_ns', 'extra_checks', 'watchdog_checks', 'repoll')}
    # Producer P publishes before delayed stop D. Without E or another
    # independent trigger the hardware may never fetch that last offer.
    late_stop = {}
    for mode in ('ref', 'producer', 'rx', 'timer'):
        trial = race.race('PDE', mode, start=511, later_rx=False)
        late_stop[mode] = [trial['fetched'], trial['retired']]
    return dict(offers=dict(n=100, seg=20, period=247000), quiet_timer_ns=model.TICK,
                gap_ns_zero_means_silent=rows, PDE_no_future_RX_fetched_retired=late_stop)


def evaluate(data):
    profile = data['profile']
    _require(profile['fit_allowed'] is False and profile['cpu_cycles'] is None and
             [profile[k] for k in ('hz','rx','tx','rx_us','tx_us')] == [100,128,512,250,0],
             'expected H3/96, no fit')
    measured = _observed(data['receive'])
    # 20 data segments of 1538 B on a 1 Gbit/s link. The boundary
    # belongs to the scheduler's END rule, not a hardware threshold.
    wire = 20 * 1538 * 8
    cases = {
        'isolated': _case(n=1, rx=0),
        'burst': _case(n=36, period=16000, rx=RX),
        'sparse': _case(n=100, period=200000, rx=RX),
        'shifted_R': _case(n=100, period=200000, rx=RX, phase=TX),
        'continuous': _case(n=36, seg=20, period=wire-1, rx=RX),
        'drained': _case(n=36, seg=20, period=wire+1, rx=RX),
        'last_TSO': _case(n=1, seg=32, rx=0),
        'busy_core': _case(n=36, seg=20, period=247000, rx=RX, stall=750000),
    }
    return dict(fit_allowed=False, observed=measured,
                synthetic=dict(units='ns', columns=list(POLICIES),
                               defaults=dict(seg=0, period=200000, phase=0, irq_wait=5000, end_lead=1000),
                               T_only='independent E', both='shared E and T',
                               coal='defer first', coalfirst='pass first, defer followers',
                               wire20_ns=wire, tx_gate_ns=TX, rx_interval_ns=RX,
                               crossover=_crossover(), cases=cases, lost_opportunities=_loss()),
                decision='retain H3; qualify guard separately; discriminate END before choosing TX64',
                unresolved=['posted write drain', 'cause visibility before IRQ', 'autonomous IRQ cost',
                            'actual lag to TCP credit', 'physical coalescer semantics'])
