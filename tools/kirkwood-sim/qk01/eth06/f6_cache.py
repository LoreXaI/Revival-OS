# SPDX-License-Identifier: GPL-3.0-or-later
"""Structural SKB accounting, Linux v6.12.119 net/core/skbuff.c:222,349,1453.

One CPU, successful allocations. Only final unshared, non-fclone TX frees
in NAPI with positive original budget enter the eligible TX count. RX SKBs
leave our scope on handoff. No external users of the per-CPU cache modelled.
"""
from itertools import product

from .sustained import require


def simulate(rx, tx, tx_first, initial, r1, recycle, rounds=64):
    require(0 <= initial < 64 and rounds > 0 and min(rx, tx) >= 0, 'cache inputs')
    # Mark TX-origin objects to distinguish reuse from prefetched heads.
    heads = [False] * initial
    peak = initial
    fills = drains = hits = 0
    for _ in range(rounds):
        for sending in (tx_first, not tx_first):
            if sending and recycle:
                for _ in range(tx):
                    heads.append(True)
                    peak = max(peak, len(heads))
                    if len(heads) == 64:
                        del heads[32:]
                        drains += 1
            if not sending and r1:
                for _ in range(rx):
                    if not heads:
                        heads.extend([False] * 16)
                        fills += 1
                        peak = max(peak, len(heads))
                    hits += heads.pop()
    acquired = fills * 16 if r1 else rx * rounds
    freed = drains * 32 if recycle else tx * rounds
    require(initial + acquired + tx*rounds == len(heads) + freed + rx*rounds,
            'unbalanced heads')
    return dict(alloc_calls=fills if r1 else acquired, acquired=acquired,
                free_calls=drains if recycle else freed, freed=freed,
                tx_to_rx=hits, final=len(heads), peak=peak)


def run():
    rows = []
    for rx, tx, first, initial in product((1, 16, 64), (0, 1, 16), (False, True), (0, 32, 63)):
        results = {label: simulate(rx, tx, first, initial, r1, recycle)
                   for label, r1, recycle in [('H3', False, False), ('R1', True, False),
                                              ('TX', False, True), ('both', True, True)]}
        rows.append(dict(rx=rx, eligible_tx=tx, tx_first=first, initial=initial, results=results))
    return dict(rounds=64, kernel='6.12.119', contexts=rows, fits=False,
                scope='Heads only. Bulk API calls and objects, no slab internals, payload, DMA or cycles.')
