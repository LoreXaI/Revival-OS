# SPDX-License-Identifier: GPL-3.0-or-later
"""Extend F6 contrasts in an isolated serial replay. All context overrides expire."""

from dataclasses import replace
from itertools import product
from unittest.mock import patch

from devices import mac, timed_mac
from qk01.eth06 import f6_napi as f6
from sim07c.ackclock import simulate
from sim07c.bridge import check


def trial(
    direction="rx",
    layout="single",
    ring=128,
    hold=0,
    period=250,
    budget=64,
    refill=64,
    tso=8,
):
    check(
        direction in ("rx", "tx")
        and layout in ("single", "dual")
        and ring in ((128, 256, 512) if direction == "rx" else (512, 1024))
        and refill in (32, 64)
        and budget in (32, 64)
        and period in (125, 250, 500),
        "domain",
    )
    tx = ring if direction == "tx" else 512
    rx = ring if direction == "rx" else 128
    # F6 has one fixed RX size in devices.mac and a separately imported refill quota.
    policy = (budget, 64, period) if direction == "tx" else (64, budget, period)
    with (
        patch.object(mac, "RX_SIZE", rx),
        patch.object(timed_mac, "REFILL", refill),
        patch.object(f6.f5, "BASE", replace(f6.f5.BASE, tx_ring=tx)),
        patch.object(f6.segmentation, "STOP", tx - 217),
        patch.dict(f6.POLICIES, mem04=policy),
    ):
        result = f6.trial(
            direction,
            layout,
            64 if layout == "single" else 128,
            "mem04",
            masked_ns=hold * 1000000,
            tso=tso,
        )
    check(
        result["network_ns"]
        == sum(result[k] for k in ("irq_ns", "napi_ex_probe_ns", "task_ex_hold_ns")),
        "contexts",
    )
    if refill != 64:
        # F6's published saturation indicator uses 64, not the experimental quota.
        for p in result["ports"]:
            del p["refill_full"]
    return result


def overload(ring, service, rounds):
    # A queue of full frames. Start with one burst, then retire up to 'service'
    # at each period end. Equal packet dose, including drain, no TCP feedback.
    occ = lost = peak = 0
    for _ in range(rounds):
        occ += 46
        lost += max(0, occ - ring)
        occ = min(occ, ring)
        peak = max(peak, occ)
        occ = max(0, occ - service)
    return {
        "ring": ring,
        "rounds": rounds,
        "service": service,
        "peak": peak,
        "dropped": lost,
        "residual": occ,
        "extra_periods": (occ + service - 1) // service,
    }


def report():
    rows = []
    for d, layouts in (("rx", (128, 256, 512)), ("tx", (512, 1024))):
        for layout, ring, hold, period in product(
            ("single", "dual"), layouts, (0, 2, 4, 8), (125, 250, 500)
        ):
            for budget, refill, tso in [(64, 64, 8)] + (
                [(32, 64, 8), ((64, 32, 8) if d == "rx" else (64, 64, 32))]
                if period == 250 and hold in (0, 4)
                else []
            ):
                case = {
                    "direction": d,
                    "layout": layout,
                    "ring": ring,
                    "hold": hold,
                    "period": period,
                    "budget": budget,
                    "refill": refill,
                    "tso": tso,
                }
                rows.append(dict(case=case, **trial(**case)))
    return {
        "f6": rows,
        "deficit": [
            overload(*a) for a in product((128, 256, 512), (40, 46, 52), (32, 256))
        ],
        "peer": [
            simulate(period=us * 1000, credit=c, production=ns)
            for us, c, ns in product(
                (16, 32, 64, 96, 128, 192, 256), (8, 32), (0, 20000, 350000)
            )
        ],
    }
