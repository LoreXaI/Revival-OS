# SPDX-License-Identifier: GPL-2.0
"""TX reclaim by observed poll-entry profile, HR-SOFTIRQ-01, ABI 2 H3.

Use one complete capture with S1 and S9 enabled and the original row order.
The caller must validate the header and the build. Units are descriptors,
not packets, skbs or interrupts saved. A poll can discover a TX completion
after a purely RX interrupt. Nothing here predicts progress without TX IRQs.
"""
from collections import Counter, defaultdict

import events

PROFILES = ('rx_only', 'rx_tx', 'tx_only', 'other', 'repoll',
            'left_edge', 'uncertain', 'missing')


def _bits(d):
    # Same non-exclusive source bits as ETH-T0 v4. EXT may also be empty.
    return (bool(d['tx_end_mask']) | (bool(d['tx_completion_mask']) << 1)
            | (bool(d['rx_mask']) << 2) | (bool(d['link_phy_bits']) << 3))


def _summary():
    return dict(polls=0, polls_with_reclaim=0, tx_reclaimed=0, tx_forced=0,
                rx=0, polls_finding_tx=0, reclaimed_in_polls_finding_tx=0,
                reclaimed_in_polls_with_rx_work=0,
                polls_without_new_cause=0, reclaimed_without_new_cause=0)


def _add(group, p, internal):
    group['polls'] += 1
    group['polls_with_reclaim'] += int(p['tx_reclaimed'] > 0)
    for k in ('tx_reclaimed', 'tx_forced', 'rx'):
        group[k] += p[k]
    if p['rx']:
        group['reclaimed_in_polls_with_rx_work'] += p['tx_reclaimed']
    if not internal:
        group['polls_without_new_cause'] += 1
        group['reclaimed_without_new_cause'] += p['tx_reclaimed']
    if internal & 2:
        # Co-occurrence within one invocation, not per-descriptor provenance.
        group['polls_finding_tx'] += 1
        group['reclaimed_in_polls_finding_tx'] += p['tx_reclaimed']


def _classify(previous, p, before, inside, crossed, problems):
    """Only a certified completion followed by one trigger is a fresh poll."""
    reasons = set(problems)
    origin = _bits(before[0]) if len(before) == 1 else None
    if not p['budget']:
        reasons.add('zero_budget')
    if p['oom'] or (previous and previous['oom']):
        reasons.add('oom_or_timer')
    if crossed:
        reasons.add('irq_at_previous_return')
    if len(before) > 1:
        reasons.add('multiple_irqs')
    if previous is None:
        return 'left_edge', reasons
    if not previous['completed']:
        if before:
            reasons.add('irq_without_prior_completion')
        elif not (previous['credit_blocked'] or previous['full_budget']):
            reasons.add('prior_short_unconfirmed')
        return ('uncertain' if reasons else 'repoll'), reasons
    if not before and not reasons:
        return 'missing', {'no_trigger'}
    if origin is not None:
        # work_tx is set only by INT_EXT_TX, never by TX_END. After an
        # uncontested completion there is no credit-blocked work left.
        if p['tx_reclaimed'] and not ((origin | inside) & 2):
            reasons.add('no_tx_completion_evidence')
        if p['rx'] and not ((origin | inside) & 4):
            reasons.add('no_rx_evidence')
        if not origin:
            reasons.add('empty_extended_class')
    if reasons:
        return 'uncertain', reasons
    if origin & 8:
        return 'other', reasons
    if origin == 4:
        return 'rx_only', reasons
    return ('rx_tx' if origin & 4 else 'tx_only'), reasons


def _port(rows):
    by_profile = {k: _summary() for k in PROFILES}
    by_bits = defaultdict(_summary)
    totals = _summary()
    issues = Counter()
    irq_none = 0
    previous = None
    crossed = False
    causes = []
    for ns, d in rows:
        if d['name'] == 'cause_main':
            if d['irq_none']:
                irq_none += 1
            else:
                causes.append(d)
            continue

        start = d['start_ns']
        if start > ns or (previous and start < previous['end_ns']):
            raise ValueError('reversed or overlapping port polls')
        inside = 0
        before = []
        problems = set()
        overlap = False
        for c in causes:
            if not c['via_irq']:
                if c['ns'] < start or c['pid'] != d['pid'] or c['hardirq']:
                    problems.add('unplaced_poll_cause')
                else:
                    # Keep an otherwise empty extended class visible too.
                    inside |= _bits(c) or 16
                continue
            if not c['hardirq']:
                problems.add('non_hardware_handler')
            # S9 is stamped *after* possible unmask, even an IRQ just
            # before that record could belong to the next poll.
            if c['ns'] >= start:
                overlap = True
                problems.add('irq_during_poll_or_tie')
            elif previous and c['entry_ns'] <= previous['end_ns']:
                problems.add('irq_at_previous_return')
            else:
                before.append(c)
        profile, reasons = _classify(previous, d, before, inside, crossed, problems)
        issues.update(reasons)
        _add(totals, d, inside)
        _add(by_profile[profile], d, inside)
        if profile in ('rx_only', 'rx_tx', 'tx_only', 'other'):
            _add(by_bits[_bits(before[0])], d, inside)
        crossed = overlap
        previous = d
        causes = []

    for k, value in totals.items():
        if sum(group[k] for group in by_profile.values()) != value:
            raise ValueError('poll conservation')
    # No S9 return, no descriptor assignment. Count right-censored evidence
    # without inventing a final poll or pretending the work cost was zero.
    edge = dict(unmatched_irqs=sum(c['via_irq'] for c in causes),
                unmatched_poll_causes=sum(1-c['via_irq'] for c in causes),
                last_irq_crossed=crossed,
                repoll_possible=bool(previous and
                                     (previous['credit_blocked'] or previous['full_budget'])),
                last_completion_observed=previous['completed'] if previous else None)
    tx = totals['tx_reclaimed']
    return dict(observed_s9=bool(previous), totals=totals, by_profile=by_profile,
                fresh_by_cause_bits=dict(by_bits), overlapping_reasons=dict(issues),
                irq_none=irq_none, right_edge=edge,
                rx_only_share_of_observed_reclaim=by_profile['rx_only']['tx_reclaimed']/tx
                if tx else None)


def report(rows, *, lost=0):
    """Summarize (ns,pid,g,e,args) by ifindex with no cross-port assignment.

    First S9 per port is left-censored. The last observed S9 is retained,
    pending causes beyond it are right-censored. No extrapolation across
    missing records, unmatched S1 pairs, time reversal or a reported loss.
    """
    rows = [r for r in rows if r[2] == 1 or r[2] == 9]
    causes = iter(events.irq_causes(rows, lost=lost))
    per_port = defaultdict(list)
    for ns, pid, g, e, args in rows:
        if (g, e) == (1, 7):
            item = next(causes)
        elif g == 9:
            item = events.decode(g, e, args)
            item.update(pid=pid, end_ns=ns)
        else:
            continue
        per_port[item['ifindex']].append((ns, item))
    return dict(ports={i: _port(stream) for i, stream in per_port.items()},
                counterfactual_identifiable=False)
