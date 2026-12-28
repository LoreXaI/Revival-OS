# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional TCP feedback experiments on a shared core. No fit or network I/O."""
from itertools import product
from statistics import median

from sim07.network import MIB, MSS, WRITE, cost
from sim07.tcp import signatures

STEP = 1_000_000 * WRITE // (4*MIB)  # us, F6 paced geometry
STEPS = 64
PULSE = (8, 9)
PATHS = ("rx", "rx_one", "tx_ordered", "tx_reorder", "tx_loss")
LOADS = (.80, .95, .99, .999, .9995)
PRICES = (0, 1, 8)


def rx_event(wait_us, outstanding=42):
    """F6 probe/race specialization in us, eligible sender, no new data or host queue."""
    # SRTT=1 ms, 1000 Hz, zero tick phase, 200 ms RTO cap. One tail per period.
    expiry = min(200_000, 2 * 1000 + (200_000 if outstanding == 1 else 2000))
    natural = 100 + wait_us + 900  # forward propagation, work ahead, ACK deferral
    duplicate = expiry + 100
    repeat = expiry < min(STEP, natural + 200)  # reverse propagation + peer handling
    # Conditional on the original being accepted first, DSACK enabled and delivered.
    return dict(repeat=repeat, dsack=repeat, ack_from_copy=repeat and max(100+wait_us, duplicate)+50 < natural)


def tx_event(wait_us, path, lost):
    """Stylised SACK evidence, not Linux loss detection or a model of RACK."""
    # Only a selective delay lets younger segments overtake the original.
    skew = .5 * wait_us if path == "tx_reorder" else 0
    hole = lost or skew > 200
    # Three younger segments at 200 us spacing plus 200 us recovery decision lag.
    repeat = lost or skew > 3*200 + 200
    return dict(hole=hole, loss=lost, repeat=repeat)


def demand(service, size):
    c = cost(service, size)
    return c.worker_us + c.network_us


def simulate(path, load, price, *, pulse=True, damp=False, omit=0, phase=0):
    """64 intervals, CPU work in us. A new recovery is charged one interval later."""
    rx = path.startswith("rx")
    if (path not in PATHS or load not in LOADS or price not in PRICES
            or (damp and rx)):
        raise ValueError("outside SIM-07B TCP grid")
    if (omit not in (0, 1, 2, 4) or (not omit and phase)
            or (omit and (path not in ("rx", "tx_reorder") or damp
                          or phase not in range(STEPS // omit)))):
        raise ValueError("invalid release schedule")
    direction = path[:2]
    base = demand(direction, WRITE)
    smb = demand("smb1", MIB) * WRITE / MIB
    background = load*STEP - base - smb
    extra = price * cost(direction, WRITE % MSS if rx else MSS).network_us
    # Queue components in CPU-us: TCP payload, SMB payload, background, recovery.
    queue = [0.] * 4
    history = []
    rate = 1.
    due = 0.
    for i in range(STEPS):
        wait = sum(queue)
        if wait >= STEP:
            raise ValueError("outside one-burst model")
        shock = 3000 if pulse and i in PULSE else 0
        # Skip entire releases. The remaining bursts retain the same geometry.
        offered_rate = 0. if omit and i % (STEPS // omit) == phase else rate
        if not offered_rate:
            event = dict(repeat=False, **(dict(dsack=False, ack_from_copy=False) if rx
                                         else dict(hole=False, loss=False)))
        elif rx:
            event = rx_event(wait, 1 if path == "rx_one" else 42)
        else:
            event = tx_event(wait, path, path == "tx_loss" and i == PULSE[0])
        offered = [base * offered_rate, smb, background + shock, due]
        work = [q + a for q, a in zip(queue, offered)]
        share = min(1., STEP / sum(work))
        served = [w * share for w in work]
        queue = [w - s for w, s in zip(work, served)]
        history.append(dict(i=i, wait_us=wait, end_us=sum(queue), pulse_us=shock,
                            demand_us=sum(offered), busy_us=sum(served), rate=offered_rate,
                            tcp_B=WRITE * served[0]/base, smb_B=WRITE * served[1]/smb,
                            recovery_us=due, next_recovery_us=extra * event["repeat"], **event))
        due = history[-1]["next_recovery_us"]
        # Counterfactual negative feedback only for a TX sender detecting loss.
        if damp:
            rate = max(.5, rate*.75) if event["repeat"] else min(1., rate+.0625)
    return history


def summarize(trace):
    """Fixed horizon. Retain the unpaid terminal recovery and unfinished CPU work."""
    tail = trace[PULSE[-1]+1:]
    def count(k):
        return sum(row[k] for row in trace) if k in trace[0] else None

    slope = (tail[-1]["end_us"] - tail[-9]["end_us"]) / 8
    return dict(events=count("repeat"), dsack=count("dsack"), ack_from_copy=count("ack_from_copy"),
                holes=count("hole"), losses=count("loss"),
                before_pulse=sum(row["repeat"] for row in trace[:PULSE[0]]),
                during_pulse=sum(trace[i]["repeat"] for i in PULSE),
                after_pulse=sum(row["repeat"] for row in tail),
                late_events=sum(row["repeat"] for row in tail[-8:]),
                late_drift_us_step=round(slope, 4), queue_end_us=round(tail[-1]["end_us"], 4),
                queue_peak_us=round(max(row["end_us"] for row in trace), 4),
                terminal_recovery_us=tail[-1]["next_recovery_us"],
                recovery_demand_us=round(count("recovery_us"), 4),
                tcp_offered_MiB=round(count("rate") * WRITE/MIB, 6),
                tcp_useful_MiB=round(count("tcp_B")/MIB, 6),
                smb_useful_MiB=round(count("smb_B")/MIB, 6),
                smb_min_step_KiB=round(min(row["smb_B"] for row in trace)/1024, 4))


def trim():
    """Fixed background and SMB. Sweep each distinct phase of a periodic omission."""
    def delta(values):
        return {key: round(f(values), 6) for key, f in
                (("min", min), ("median", median), ("max", max))}

    results = []
    for path, price in product(("rx", "tx_reorder"), (1, 8)):
        ref = simulate(path, .999, price)
        reference_B = sum(r["tcp_B"] + r["smb_B"] for r in ref)
        for omit in (1, 2, 4):
            aggregate, smb, events = [], [], []
            for phase in range(STEPS // omit):
                run = simulate(path, .999, price, omit=omit, phase=phase)
                ds = sum(r["smb_B"] - b["smb_B"] for r, b in zip(run, ref))
                dt = sum(r["tcp_B"] - b["tcp_B"] for r, b in zip(run, ref))
                aggregate.append((ds + dt) / MIB)
                smb.append(ds / MIB)
                events.append(sum(r["repeat"] - b["repeat"] for r, b in zip(run, ref)))
            results.append(dict(path=path, price=price, load=.999, omitted=omit,
                                phases=len(events), tcp_offered_MiB=(STEPS-omit)*WRITE/MIB,
                                gain_possible=(2*STEPS-omit)*WRITE > reference_B,
                                combined_gain_phases=sum(a > 0 for a in aggregate),
                                combined_delta_MiB=delta(aggregate), smb_delta_MiB=delta(smb),
                                events_delta=delta(events)))
    return results


def report():
    rows = []
    for path, load in product(PATHS, LOADS):
        # A no-shock control retains the exogenous TX loss, where specified.
        controls = [(0, True, False), (1, True, False), (8, True, False), (8, False, False)]
        if path.startswith("tx"):
            controls += [(1, True, True), (8, True, True)]
        for price, pulse, damp in controls:
            trace = simulate(path, load, price, pulse=pulse, damp=damp)
            rows.append(dict(path=path, load=load, price=price, pulse=pulse, damp=damp,
                             **summarize(trace)))
    return dict(schema="sim07b-tcp-v1", synthetic=True, fit_allowed=False,
                historical85=signatures(), step_us=STEP, steps=STEPS, pulse_steps=list(PULSE),
                pulse_us_per_step=3000, smb_offered_MiB=STEPS*WRITE/MIB,
                nominal_recovery_us={"rx": cost("rx", WRITE % MSS).network_us,
                                     "tx": cost("tx", MSS).network_us},
                scope="Conditional CPU service, no physical threshold or Linux cwnd prediction.",
                rows=rows, trim=trim())
