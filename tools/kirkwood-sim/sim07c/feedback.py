# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic TX feedback at fixed useful demand. No devices, packet capture or fitting."""

import json
from collections import deque
from hashlib import sha256
from itertools import pairwise, product

from sim07.network import MIB, MSS, ROOT, WRITE, cost
from sim07b.tcp import PULSE, STEP, demand, tx_event

HORIZON = 4_000_000 // STEP
STAGES = ("cpu", "middle", "receiver")
LOADS = (0.99, 0.999)
PRICES = (0, 1, 4)
PIN = "fa51c990ea990f52c89dc8f6a4ae9b175762b3a14646188082d5c07c4ea64790"
CAPACITY = WRITE * 1.25
EPS = 1e-6


class Fifo:
    """Preserve the order and purpose of both useful and redundant traffic."""

    def __init__(self):
        self.items = deque()
        self.pending = 0.0

    def serve(self, batches, capacity):
        for size, duplicate in batches:
            if size > 0:
                self.items.append((size, duplicate))
                self.pending += size
        out = []
        while self.items and capacity > 0:
            size, duplicate = self.items.popleft()
            sent = min(capacity, size)
            out.append((sent, duplicate))
            capacity -= sent
            self.pending -= sent
            if sent < size:
                self.items.appendleft((size - sent, duplicate))
        if not self.items:
            self.pending = 0.0
        return out


def simulate(stage, read, load, price, *, selective=True, damp=False, pulse=True):
    """Emit one end-of-step sample including any post-horizon drain."""
    if (
        stage not in STAGES
        or read not in (1, 8)
        or load not in LOADS
        or price not in PRICES
    ):
        raise ValueError("outside SIM-07C grid")
    cpu_tx = demand("tx", WRITE)
    cpu_smb = demand(f"smb{read}", read * MIB) * WRITE / (read * MIB)
    # Same exogenous work across READ sizes.
    background = load * STEP - cpu_tx - demand("smb1", MIB) * WRITE / MIB
    unit = price * cost("tx", MSS).network_us
    middle, receiver = Fifo(), Fifo()
    queue = [0.0] * 3
    admitted = tcp = prepared = system = duplicate = 0.0
    due = False
    rate = 1.0
    trace = []
    for i in range(HORIZON + 64):
        active = i < HORIZON
        offered = min(i + 1, HORIZON) * WRITE
        admit = min(offered - admitted, WRITE * rate)
        admitted += admit
        previous = {
            "cpu": sum(queue),
            "middle": middle.pending * STEP / CAPACITY,
            "receiver": receiver.pending * STEP / CAPACITY,
        }
        # Extra evidence of selective delay is an assumption, never a property of FIFO.
        event = tx_event(
            previous[stage], "tx_reorder" if selective else "tx_ordered", False
        )
        repeat = bool(admit and event["repeat"])
        shock = pulse and i in PULSE
        ambient = (background if active else 0) + (
            3000 if shock and stage == "cpu" else 0
        )
        work = [
            q + a
            for q, a in zip(queue, (cpu_tx * admit / WRITE, cpu_smb * active, ambient))
        ]
        recovery = unit * due
        ratio = min(1.0, (STEP - recovery) / sum(work)) if sum(work) else 1.0
        served = [w * ratio for w in work]
        queue = [w - s for w, s in zip(work, served)]
        system += served[2]
        prepared += WRITE * served[1] / cpu_smb
        bursts = [(MSS * due, True), (WRITE * served[0] / cpu_tx, False)]
        launched = middle.serve(bursts, 0 if shock and stage == "middle" else CAPACITY)
        received = receiver.serve(
            launched, 0 if shock and stage == "receiver" else CAPACITY
        )
        tcp += sum(n for n, redundant in received if not redundant)
        duplicate += sum(n for n, redundant in received if redundant)
        smb = int((prepared + EPS) // (read * MIB)) * read * MIB
        due = repeat
        trace.append(
            {
                "step": i + 1,
                "offered": offered,
                "admitted": admitted,
                "tcp": tcp,
                "smb": smb,
                "prepared": prepared,
                "background": system,
                "duplicate": duplicate,
                "cpu": sum(queue),
                "cpu_busy": sum(served) + recovery,
                "recovery": recovery,
                "cpu_demand": sum(work) - previous["cpu"] + recovery,
                "middle": middle.pending,
                "receiver": receiver.pending,
                "repeat": repeat,
                "hole": bool(admit and event["hole"]),
            }
        )
        if damp:
            rate = max(0.5, rate * 0.75) if repeat else min(1.25, rate + 0.0625)
        if (
            i + 1 >= HORIZON
            and not due
            and admitted == offered
            and sum(queue) == middle.pending == receiver.pending == 0
        ):
            return trace
    raise ValueError("drain exceeds model horizon")


def cadence(trace, field, quantum):
    """Crossings may coincide. Include start and follow to full delivery."""
    marks = [0]
    for r in trace:
        total = int((r[field] + EPS) // quantum)
        marks.extend([r["step"] * STEP] * (total + 1 - len(marks)))
    gaps = [b - a for a, b in pairwise(marks)]
    return {
        "first_us": marks[1],
        "max_gap_us": max(gaps),
        "pauses_ge500ms": sum(g >= 500000 for g in gaps),
        "last_us": marks[-1],
    }


def summarize(trace, read):
    fixed = trace[:HORIZON]
    end = fixed[-1]
    total = end["offered"]
    last = trace[-1]
    if max(abs(last[k] - total) for k in ("admitted", "tcp", "prepared", "smb")) > EPS:
        raise ValueError("incomplete service")
    seconds = HORIZON * STEP / 1e6
    times = [0] + [
        r["step"] * STEP
        for i, r in enumerate(trace)
        if r["tcp"] > (trace[i - 1]["tcp"] if i else 0) + EPS
    ]
    progress = []
    for s in range(1, int(seconds) + 1):
        block = fixed[(s - 1) * 64 : s * 64]
        b = block[-1]
        progress.append(
            [
                round(b["tcp"] / MIB, 5),
                round(b["prepared"] / MIB, 5),
                b["smb"] // MIB,
                round(b["background"], 3),
                round(sum(r["cpu_busy"] for r in block), 3),
            ]
        )
    return {
        "events": sum(r["repeat"] for r in fixed),
        "holes": sum(r["hole"] for r in fixed),
        "late_events": sum(r["repeat"] for r in fixed[-8:]),
        "late_drift_us_step": round((end["cpu"] - fixed[-9]["cpu"]) / 8, 4),
        "cpu_end_us": round(end["cpu"], 4),
        "recovery_us": round(sum(r["recovery"] for r in fixed), 4),
        "unpaid_events": int(end["repeat"]),
        "cpu_peak_us": round(max(r["cpu"] for r in fixed), 4),
        "middle_peak_B": round(max(r["middle"] for r in fixed), 3),
        "receiver_peak_B": round(max(r["receiver"] for r in fixed), 3),
        "admitted_MiB": end["admitted"] / MIB,
        "background_us": round(end["background"], 3),
        "tcp_MiB_s": round(end["tcp"] / MIB / seconds, 6),
        "smb_MiB_s": end["smb"] / MIB / seconds,
        "combined_MiB_s": round((end["tcp"] + end["smb"]) / MIB / seconds, 6),
        "after_drain_MiB_s": round(2 * total / MIB * 1e6 / (last["step"] * STEP), 6),
        "drain_steps": last["step"] - HORIZON,
        "tcp_first_us": next(r["step"] * STEP for r in trace if r["tcp"] > 0),
        "tcp_longest_step_gap_us": max(b - a for a, b in pairwise(times)),
        "drained_events": sum(r["repeat"] for r in trace[HORIZON:]),
        "tcp_MiB": cadence(trace, "tcp", MIB),
        "prepared_MiB": cadence(trace, "prepared", MIB),
        "delivered_MiB": cadence(trace, "smb", MIB),
        "native": cadence(trace, "smb", read * MIB),
        "seconds": progress,
    }


def historical():
    raw = (ROOT.parent / "sim07/v2/tcp.json").read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("SIM-07B TCP archive changed")
    trim = json.loads(raw)["trim"]
    return {
        "sha256": PIN,
        "phases": sum(r["phases"] for r in trim),
        "impossible": sum(r["phases"] for r in trim if not r["gain_possible"]),
        "improvements": sum(r["combined_gain_phases"] for r in trim),
    }


def report():
    rows = []
    for stage, read, load in product(STAGES, (1, 8), LOADS):
        for price, selective, damp, pulse in (
            (0, True, False, True),
            (1, True, False, True),
            (4, True, False, True),
            (4, True, True, True),
            (4, False, False, True),
            (4, True, False, False),
        ):
            trace = simulate(
                stage, read, load, price, selective=selective, damp=damp, pulse=pulse
            )
            rows.append(
                dict(
                    stage=stage,
                    read_MiB=read,
                    load=load,
                    price=price,
                    selective=selective,
                    damp=damp,
                    pulse=pulse,
                    **summarize(trace, read),
                )
            )
    return {
        "schema": "sim07c-feedback-v1",
        "synthetic": True,
        "fit_allowed": False,
        "prior_trim": historical(),
        "step_us": STEP,
        "fixed_steps": HORIZON,
        "pulse_steps_zero_based": list(PULSE),
        "service_B_step": CAPACITY,
        "offered_MiB_per_service": HORIZON * WRITE // MIB,
        "seconds_columns": [
            "tcp_cumulative_MiB",
            "prepared_cumulative_MiB",
            "smb_cumulative_MiB",
            "background_cumulative_us",
            "busy_interval_us",
        ],
        "rows": rows,
    }
