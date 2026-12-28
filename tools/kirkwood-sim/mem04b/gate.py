# SPDX-License-Identifier: GPL-3.0-or-later
"""Predict the first return before observing the sender. Reuse FLIGHT unmodified."""

from pathlib import Path
from unittest.mock import patch

from mem04 import admission, boundary, budget, flight, lowat, transfer

HERE = Path(__file__).parent


def plan(edge=False):
    rows = [dict(admission.plan()[0], delay_us=0, peer=-1)]
    for i, (clamp, m) in enumerate(
        ((52000, 1360), (61000, 1200)) if edge else admission.PEERS
    ):
        w = clamp // 1448 * 1448
        stairs = list(admission.stairs(m, w, 1048712))
        for j in (
            [15, 16, 17, 18, 31, 32, 33, len(stairs)]
            if edge
            else [14, 15, 16, len(stairs)]
        ):
            x, q, _ = stairs[j - 1]
            last = j == len(stairs)
            cases = [(0, 0), (6000, 0)]
            if last:
                cases += [
                    (d, off) for d in (0, 1200, 6000) for off in (-8 * m, -3 * m, 2)
                ]
                cases += [(1200, 0)]
            if edge:
                cases = [
                    (d, off)
                    for d in (0, 1200, 12000)
                    for off in ([-8 * m, -3 * m, 0, 2] if last else [0])
                ]
            for delay, delta in cases[:: 1 if i % 2 == 0 else -1]:
                rows.append(
                    dict(
                        rows[0],
                        size=1048712 if last else x + 1,
                        peer=i,
                        window=w,
                        clamp=clamp,
                        mss=m,
                        step=j,
                        offset=x,
                        arm=str(q + delta),
                        delta=delta,
                        delay_us=delay,
                        pause_ms=len(rows),
                    )
                )
    return rows


def predict(c, corrected=True):
    m, w, s = c["mss"], c["window"], int(c["arm"])
    g = m * (w // (2 * m))
    for j, (x, q, _) in enumerate(admission.stairs(m, w, c["size"]), 1):
        previous = ((j - 1 if corrected else j + 1) // 16) * 16
        flush_us = (
            (10 * m + (previous if corrected else previous - 2) * g) * 2300 / 1048576
            if previous
            else 0
        )
        released = sum(
            5 * m + 768
            for k in (5, 10)
            if flush_us >= max(c["delay_us"], (m + 90) * 8 * k / 100 + 250)
        )
        if q - released >= s:
            return x
    return c["size"]


def source(edge=False):
    with patch.object(admission, "plan", return_value=plan(edge)):
        return flight.instrument()


def acquire(lab, work, edge=False):
    from sim07c.guest import run

    class Gate(run.Conditioner):
        edge = None

        def when(self, ns, side, frame):
            target = super().when(ns, side, frame)
            if not side and self.due[0] > ns and self.edge is None:
                self.edge = ns + self.case["delay_us"] * 1000
            if side and self.edge and self.acks and target is not None:
                target = self.due[1] = max(target, self.edge)
                self.max_target = max(self.max_target, target - ns)
            return target

    with (
        patch.multiple(
            lowat,
            plan=lambda: plan(edge),
            instrument=lambda: source(edge),
            EXTRA=budget.FIELDS + ["advanced", "charged"],
        ),
        patch.object(transfer, "EXTRA", []),
        patch.multiple(run, summary=boundary.capture, Conditioner=Gate),
    ):
        lowat.acquire(lab, work, plan_file=HERE / ("EDGE.md" if edge else "PLAN.md"))
