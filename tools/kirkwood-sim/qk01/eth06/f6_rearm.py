# SPDX-License-Identifier: GPL-3.0-or-later
"""Counterfactual only at the return boundary of the existing C2 poll model."""
from collections import Counter
from itertools import product

from . import ports  # registers the SIM-05 modules via the QK-01 bridge
from .sustained import require
from devices.mac import Mac


def cycle(tx, rx, arrival, inject_missed, fault, conditional):
    """Assume instant mask visibility, no asynchronous step inside a callback."""
    mac = Mac(stage='c2')
    mac.arrive(tx=tx, rx=rx)
    require(mac.irq(), 'initial interrupt')
    results = Counter()
    if inject_missed:
        mac._schedule()  # second scheduling request, not an observed interrupt
    injected = False
    for step in range(24):
        if mac.line:
            require(mac.irq(), 'line')
        if mac.timer:
            require(mac.retry(), 'timer')
        if not mac.scheduled:
            break
        before = mac.masked
        options = {fault: 1} if fault and not results["alloc_errors"] and not results["map_errors"] else {}
        d = mac.poll(64, **options)
        results['polls'] += 1
        for key in ('tx', 'rx', 'refill', 'map_errors', 'alloc_errors'):
            results[key] += d[key]
        denied = d['complete'] and not d['completed']
        # Mac.poll models H3. Outside the callback, suppress only its final
        # mask change if completion was refused and another poll is guaranteed.
        if denied and conditional:
            require(mac.scheduled and d['rearm'], 'MISSED must reschedule')
            mac.masked = before
        else:
            results['writes'] += d['rearm']
        results['denied'] += int(denied)
        if d['complete'] and not injected:
            mac.arrive(**arrival)
            injected = True
    else:
        raise ValueError('drain stalled')
    require(injected and results["alloc_errors"] + results["map_errors"] == int(bool(fault)) and
            not any(mac.pending().values()) and not mac.masked and
            not mac.tx_drops and not mac.rx_drops and not mac.timer and not mac.line
            and not mac.scheduled and results['rx'] == results['refill'] == rx+arrival['rx']
            and results['tx'] == tx+arrival['tx'], 'unreleased work')
    return dict(results, irq=mac.irq_entries)


def run():
    contexts = []
    for missed, fault in product((False, True), (None,'fail_at','map_error_at')):
        pairs = []
        for tx, rx, (a,b) in product((0,1,63,64,65,128), (1,16,63,64,65,96),
                                    ((0,0),(1,0),(0,1),(32,16))):
            pair = [cycle(tx,rx,dict(tx=a,rx=b),missed,fault,c) for c in (False,True)]
            require(all(pair[0][k]==pair[1][k] for k in
                        ('tx','rx','refill','alloc_errors','map_errors')), 'unequal service')
            pairs.append(pair)
        contexts.append(dict(missed=missed, failure=fault, matched=len(pairs),
                changed=sum(a!=b for a,b in pairs),
                deltas={key:dict(Counter(str(b[key]-a[key]) for a,b in pairs))
                        for key in ('irq','polls','writes','denied')}))
    return dict(schema='eth06-f6-rearm-v1',fit_allowed=False,promotion=False,
                sign='conditional minus H3',contexts=contexts,
                scope='Atomic C2 callbacks, forced MISSED only. No timing, busy polling, '
                      'NETPOLL, teardown, Orion propagation, or deferred IRQ timer. '
                      'Second arrival after first completion request. Immediate OOM timer firing after pending IRQ, not wall time. Fault at first refill if enabled.')
