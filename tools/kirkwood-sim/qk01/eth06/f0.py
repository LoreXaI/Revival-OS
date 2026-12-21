# SPDX-License-Identifier: GPL-3.0-or-later
"""Prespecified screening of the cost of the dashboard observer on one core."""
from statistics import median

from mem03.closure.observer import load, PINS
from mem03.closure.stock import require
from .analysis import gaps

ORDER = ((False, True), (True, False), (True, False), (False, True))
TICK = 10_000_000


def protocol():
    return dict(schema="eth06-f0-v1", parent=PINS["protocol-v1.json"], profile="H3-S1-stock",
                source="synthetic RAM", payload_B=49*2**20, read_B=[8*2**20]*6+[2**20],
                dashboard_on=[v for pair in ORDER for v in pair], health_guard="always",
                primary="NAS busy_ns per GET, ON minus OFF", unit_ns=TICK,
                secondary=["worker", "system", "delivery gaps", "elapsed", "retransmissions"],
                mechanism="observer contention may increase busy time, magnitude unknown",
                resolution="max(100 ms, 10% median OFF); all pairs same sign, both order medians beyond",
                stress="subtract entire possible outer host margins from higher busy arm and ten ticks over two rounds of five busy fields",
                max_attempts=8, stop="guard, coverage, scope, telemetry or integrity failure",
                retry="none in block; technical failure requires review and new ID",
                service_decision="separate six pairs including service probe under MEM-03 limits",
                fit_allowed=False, promotion=False)


def positive_int(n):
    return type(n) is int and n >= 0


def measure(row):
    require(type(row['dashboard_on']) is bool and row['verified'] is True, 'invalid trial')
    samples = row['dashboard_ns']
    require((len(samples) >= 3 if row['dashboard_on'] else not samples)
            and all(positive_int(v) and v for v in samples), 'dashboard coverage')
    ticks = row['ticks']
    require(len(ticks) == 8 and all(map(positive_int, ticks)), 'host ticks')
    edges = row['extra_upper_ns']
    require(len(edges) == 2 and all(positive_int(x) and x <= 600_000_000 for x in edges),
            'outer timing')
    require(positive_int(row['worker_ticks']) and positive_int(row['elapsed_ns']), 'timing')
    busy = sum(ticks[k] for k in (0, 1, 2, 5, 6))*TICK
    return dict(busy_ns=busy, system_ns=ticks[2]*TICK, worker_ns=row['worker_ticks']*TICK,
                external_est_ns=busy-row['worker_ticks']*TICK, elapsed_ns=row['elapsed_ns'],
                gap45_ns=gaps(row)[4], extra_upper_ns=sum(edges),
                dashboard_max_ns=max(samples, default=None))


def screen(rows):
    require(len(rows) == 8 and len({r['id'] for r in rows}) == 8, 'incomplete or repeated')
    require([r['dashboard_on'] for r in rows] == protocol()['dashboard_on'], 'observer sequence')
    require(len({r['session'] for r in rows}) == 1 and rows[0]['session'], 'session mix')
    measurements = [measure(r) for r in rows]
    off = [m['busy_ns'] for r, m in zip(rows, measurements) if not r['dashboard_on']]
    floor = load("protocol-v1.json")["AA"]["inherited"]["busy_ns"]
    limit = max(floor["floor"], median(off)*floor["max_ppm"]/1e6)
    paired = []
    for i, (first, _) in enumerate(ORDER):
        a,b = measurements[2*i:2*i+2]
        on,off = (a,b) if first else (b,a)
        delta = {k:on[k]-off[k] for k in on if k not in ('extra_upper_ns','dashboard_max_ns')}
        # Sensitivity to endpoint skew only, not a statistical confidence bound.
        lo = delta['busy_ns']-on['extra_upper_ns']-10*TICK
        hi = delta['busy_ns']+off['extra_upper_ns']+10*TICK
        paired.append(dict(order="10" if first else "01", delta=delta,
                           sensitivity_ns=[lo,hi]))
    def consistent(values):
        return min(values)>0 and all(median([v for p,v in zip(paired,values)
                                             if p['order']==s])>limit for s in ("01","10"))
    delta = [p['delta']['busy_ns'] for p in paired]
    sign = 1 if consistent(delta) else -1 if consistent([-v for v in delta]) else 0
    survives = bool(sign) and all(sign*p["sensitivity_ns"][int(sign<0)] > 0 for p in paired)
    return dict(order_sign=sign, survives_edge_stress=survives, threshold_ns=limit,
                median_busy_delta_ns=median(delta), pairs=paired, measurements=measurements,
                diagnostic_only=True, fit_allowed=False, promotion=False)
