# SPDX-License-Identifier: GPL-2.0
"""Decode HR-SOFTIRQ-01 (PHY01 ABI 2, ARM LE, UP, PREEMPT_NONE, 100 Hz).

The caller validates the capture header, enabled groups and stop reason.
Stream routines expect (ns, pid, group, event, args) in original record order.
Use only lossless traces with all relevant groups enabled. Time is monotonic
wall time. Intervals include any hard IRQ preemption and the probes themselves.
An IRQ is neither a packet nor evidence that a specific poll serviced it.
"""
_SCHEMA = {
    (1, 7): 'cause_main ifindex hardirq cause mask cause_ext via_irq command',
    (1, 9): 'irq_enter ifindex irq',
    (1, 16): 'kick_exit ifindex queue result start_lo start_hi',
    (2, 10): ('rx_unmapped ifindex queue slot occupied buffer_bytes frame_bytes '
              'cmd_sts ring_size work_rx_refill oom rx_curr_desc rx_used_desc'),
    (7, 1): 'sched_switch prev next state preempt',
    (7, 2): 'sched_wake task',
    (7, 3): 'sched_new task',
    (7, 8): 'softirq_enter vector',
    (7, 9): 'softirq_exit vector',
    (8, 1): 'tick_enter jiffies cpu oneshot',
    (8, 2): 'tick_exit jiffies cpu oneshot',
    (9, 1): ('poll_exit ifindex budget work_done rx tx_reclaimed refilled '
             'start_lo start_hi flags work_rx work_rx_refill tx_forced'),
}
NAMES = {k: v.split()[0] for k, v in _SCHEMA.items()}
FIELDS = {k: tuple(v.split()[1:]) for k, v in _SCHEMA.items()}
U32 = (1 << 32) - 1
NET_RX = 3
KICKS = ('unknown', 'already_active', 'pointer_equal', 'enable_issued')


def _check(test, reason):
    if not test:
        raise ValueError(reason)


def _cause(d):
    # mv643xx_eth_collect_events. in_hardirq() is a mask, not a boolean.
    c, x, mask, command = d['cause'], d['cause_ext'], d['mask'], d['command']
    _check(not (mask & ~0x07F803FE or c & ~mask), 'unmasked cause')
    _check(d['via_irq'] <= 1 and (c or d['via_irq']), 'empty poll cause')
    _check(not d['hardirq'] & ~0x000F0000, 'hardirq mask')
    _check(not x or c & 2, 'extension not read')
    _check(command <= 255 and (not command or c & ~2), 'command not read')
    tx_end = (c >> 19) & 255
    d.update(rx_mask=(c >> 2) & 255, tx_end_mask=tx_end,
             tx_end_work_mask=tx_end & ~command, tx_completion_mask=x & 255,
             link_phy_bits=x & 0x00110000, ext_read=bool(c & 2),
             command_read=bool(c & ~2), irq_none=not c)


def _rx_error(d):
    # After unmap, before refill. Occupancy includes any completed descriptors
    # not yet examined. It cannot prove how many buffers DMA still owns.
    c, n, slot, occupied = d['cmd_sts'], d['ring_size'], d['slot'], d['occupied']
    _check(c & 1 and not (c >> 31), 'not CPU-owned ERROR_SUMMARY')
    _check(slot < n and occupied < n and d['rx_curr_desc'] == (slot + 1) % n
           and d['rx_used_desc'] == (slot + 1 + occupied) % n, 'ring')
    _check(d['queue'] < 8 and d['work_rx_refill'] <= 255
           and d['work_rx_refill'] & (1 << d['queue']) and d['oom'] <= 1, 'refill')
    _check(d['frame_bytes'] <= 65535 and d['buffer_bytes'] <= 65535, 'u16')
    # Historical QNAP mvEthRegs.h, not verified error types for the H3 MAC.
    code = (c >> 1) & 3
    d.update(first=bool(c & (1 << 27)), last=bool(c & (1 << 26)), error_summary=True,
             code_bits=code, historical_hint=('CRC', 'overrun', 'max_length', 'resource')[code],
             subtype_confirmed=False, refill_debt=n - occupied)


def _poll(d):
    b, w, rx, tx = d['budget'], d['work_done'], d['rx'], d['tx_reclaimed']
    f, ref = d['flags'], d['refilled']
    blocked, oom, completed = (bool(f & bit) for bit in (1, 2, 4))
    _check(f <= 7 and rx <= w <= b <= 0x7FFFFFFF and tx <= 64
           and ref + (oom and b > 0) <= 64, 'poll credits')
    _check(d['work_rx'] <= 255 and d['work_rx_refill'] <= 255, 'poll masks')
    _check(not d['tx_forced'] or w > rx, 'forced reclaim without link event')
    _check(not completed or (w < b and not blocked), 'poll completion')
    _check(not blocked or (w < b and not d['work_rx'] and
                           (tx == 64 or (ref == 64 and d['work_rx_refill']))),
           'credit exit')
    _check(b or not (tx or ref), 'zero budget')
    d.update(start_ns=d['start_lo'] | (d['start_hi'] << 32), link_events=w-rx,
             returned=b if blocked else w, credit_blocked=blocked, oom=oom,
             completed=completed, full_budget=bool(b and w == b))


def decode(group, event, args):
    """Decode useful words or all 12 words of one record. Refuse nonzero padding."""
    key = group, event
    _check(type(group) is int and type(event) is int and key in FIELDS, 'event')
    keys = FIELDS[key]
    _check(len(args) in (len(keys), 12) and not any(args[len(keys):])
           and all(type(x) is int and 0 <= x <= U32 for x in args), 'arguments')
    d = dict(zip(keys, args), name=NAMES[key])
    if 'ifindex' in d:
        _check(d['ifindex'] > 0, 'interface')
    if key == (1, 7):
        _cause(d)
    elif key == (1, 16):
        _check(d['queue'] < 8 and d['result'] < len(KICKS), 'kick')
        d['outcome'] = KICKS[d['result']]
        d['start_ns'] = (d['start_lo'] | (d['start_hi'] << 32)) or None
    elif group == 2:
        _rx_error(d)
    elif key == (7, 1):
        _check(d['prev'] != d['next'] and d['preempt'] <= 1, 'switch')
    elif key in ((7, 8), (7, 9)):
        _check(d['vector'] < 10, 'softirq vector')
    elif group == 8:
        _check(not d['cpu'] and not d['oneshot'], 'not UP periodic')
    elif group == 9:
        _poll(d)
    return d


def _ordered(rows, lost):
    _check(lost == 0, 'lossy capture')
    prev = 0
    for ns, pid, g, e, args in rows:
        _check(prev <= ns, 'clock regression')
        prev = ns
        yield ns, pid, g, e, args


def net_rx_actions(rows, *, lost=0):
    """Associate all H3 polls with S7 NET_RX actions. Requires S7+S9.

    Zero polls in an action is possible. Keep non-NET_RX polls separate and
    reject missing or contradictory action boundaries. The PID is current,
    not necessarily the receiver or the process responsible for this traffic.
    """
    actions, outside = [], []
    active = None
    for ns, pid, g, e, args in _ordered(rows, lost):
        if g == 7 and e in (8, 9):
            vector = decode(g, e, args)['vector']
            if e == 8:
                _check(active is None, 'duplicate vector entry')
                active = dict(start_ns=ns, pid=pid, vector=vector, polls=[])
            else:
                _check(active and active['vector'] == vector and active['pid'] == pid,
                       'unmatched vector exit')
                if vector == NET_RX:
                    active.update(end_ns=ns, duration_ns=ns-active['start_ns'],
                                  poll_count=len(active['polls']))
                    actions.append(active)
                active = None
        elif g == 9:
            p = decode(g, e, args)
            _check(p['start_ns'] <= ns, 'future poll')
            p.update(pid=pid, end_ns=ns, duration_ns=ns-p['start_ns'])
            if active and active['vector'] == NET_RX:
                _check(pid == active['pid'] and active['start_ns'] <= p['start_ns'],
                       'crossed action')
                active['polls'].append(p)
            else:
                outside.append(p)
    _check(active is None, 'unfinished vector')
    return dict(actions=actions, outside=outside)


def ticks(rows, *, lost=0):
    """Bound each observed tick_periodic() update. Electrical IRQ delay unknown."""
    result = []
    start = prior = None
    for ns, pid, g, e, args in _ordered(rows, lost):
        if g != 8:
            continue
        j = decode(g, e, args)['jiffies']
        if e == 1:
            _check(start is None and (prior is None or j == prior), 'tick gap')
            start, owner, before = ns, pid, j
        else:
            _check(start is not None and owner == pid and j == (before + 1) & U32,
                   'tick update')
            result.append(dict(start_ns=start, end_ns=ns, pid=pid, before=before, after=j))
            start, prior = None, j
    _check(start is None, 'unfinished tick')
    return result


def scheduler(rows, tid, *, lost=0):
    """S7 off-CPU decomposition between two records known to run on tid.

    A nonzero state alone cannot establish blocking. Require matching wake
    before resumption, or an explicitly preempted switch. Reject ambiguous
    spans rather than interpreting sleep as socket wait. No PID reuse allowed.
    """
    running = True
    pairs = wake_current = 0
    start = away = wake = None
    blocked = ready = 0
    intervals = []
    for ns, current, g, e, args in _ordered(rows, lost):
        if start is None:
            _check(tid > 0 and current == tid, 'missing initial task boundary')
            start = ns
        if g != 7 or e not in (1, 2, 3):
            continue
        d = decode(g, e, args)
        if e == 1:
            _check(d['prev'] == current, 'switch owner')
            if current == tid:
                _check(running, 'duplicate exit')
                running = False
                away = ns
                wake = ns if d['preempt'] or not d['state'] else None
            elif d['next'] == tid:
                _check(not running and wake is not None, 'incomplete wake')
                blocked += wake-away
                ready += ns-wake
                pairs += 1
                intervals.append((away, wake, ns))
                running = True
        elif d['task'] == tid:
            _check(e != 3, 'identity changed')
            if running:
                _check(current == tid, 'wake outside current')
                wake_current += 1
            else:
                _check(wake is None, 'ambiguous wake')
                wake = ns
    _check(start is not None and running and current == tid, 'missing final task boundary')
    return dict(pairs=pairs, blocked_ns=blocked, ready_ns=ready,
                on_cpu_span_ns=ns-start-blocked-ready, wakes_while_current=wake_current,
                away_wake_resume_ns=intervals)


def irq_causes(rows, *, lost=0):
    """Pair S1.9 with S1.7 per handler, including IRQ_NONE and netpoll.

    A nonempty poll collection has no entry record. No temporal one-to-one
    pairing with NET_RX is implied. TX completion does not identify an ACK.
    """
    pending = None
    causes = []
    for ns, pid, g, e, args in _ordered(rows, lost):
        if g != 1 or e == 16:
            continue
        d = decode(g, e, args)
        if e == 9:
            _check(pending is None, 'overlapping IRQ handlers')
            pending = ns, pid, d['ifindex'], d['irq']
            continue
        if d['via_irq']:
            _check(pending and pending[1:3] == (pid, d['ifindex']), 'IRQ mismatch')
            d.update(entry_ns=pending[0], irq=pending[3])
            pending = None
        else:
            _check(pending is None, 'poll inside IRQ handler')
        d.update(ns=ns, pid=pid)
        causes.append(d)
    _check(pending is None, 'missing IRQ cause')
    return causes


def nic_counts(rows, *, lost=0):
    """Per interface, separately count IRQ causes, poll causes, kicks and work.

    Requires S1+S9. Cause classes overlap. 'pointer_equal' is the driver's
    empty test, not a reclaimed count. 'enable_issued' means a command was
    written, without claiming progress or a completed transmission.
    """
    from collections import Counter

    def empty():
        return dict(irq=Counter(), poll=Counter(), kicks=Counter(), work=Counter())

    stats = {}
    nic = [r for r in _ordered(rows, lost) if r[2] in (1, 9)]
    for cause in irq_causes(nic):
        s = stats.setdefault(cause['ifindex'], empty())
        c = s['irq' if cause['via_irq'] else 'poll']
        c['collections'] += 1
        c['irq_none'] += int(cause['irq_none'])
        c['hardirq'] += int(bool(cause['hardirq']))
        bits = 0
        # ETH-T0 v4 order. The two registers are read successively.
        for bit, field in enumerate(('tx_end_mask', 'tx_completion_mask',
                                     'rx_mask', 'link_phy_bits')):
            if cause[field]:
                c[field] += 1
                bits |= 1 << bit
        # ETH-T0 v4 keeps empty EXT summaries separate from IRQ_NONE.
        if not bits and not cause['irq_none']:
            bits = 16
        c[f'combination_{bits}'] += 1
        c['tx_end_work_mask'] += int(bool(cause['tx_end_work_mask']))
    for ns, _, g, e, args in nic:
        if (g, e) not in ((1, 16), (9, 1)):
            continue
        d = decode(g, e, args)
        s = stats.setdefault(d['ifindex'], empty())
        if g == 1:
            _check(d['start_ns'] is None or d['start_ns'] <= ns, 'future kick')
            s['kicks']['calls'] += 1
            s['kicks'][d['outcome']] += 1
        else:
            _check(d['start_ns'] <= ns, 'future poll')
            s['work']['polls'] += 1
            s['work']['duration_ns'] += ns - d['start_ns']
            for field in ('rx', 'refilled', 'tx_reclaimed', 'tx_forced', 'link_events',
                          'full_budget', 'credit_blocked', 'completed', 'oom'):
                s['work'][field] += int(d[field])
    return stats
